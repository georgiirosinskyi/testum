"""Helpers of the server that keep no state: package resources and versions, built pages, points,
startup log, network addresses, access decorators and the error middleware."""

import ipaddress
import json
import logging
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import Optional

import aiohttp
from aiohttp import web

from webquiz import __version__ as package_version

from .config import WebQuizConfig
from .translations import get_translations

logger = logging.getLogger(__name__)


def read_package_resource(filename: str) -> str:
    """Read a file from the webquiz package resources.

    Args:
        filename: Name of the resource file to read

    Returns:
        Content of the resource file as string

    Raises:
        Various exceptions if file cannot be read
    """
    try:
        # Try modern importlib.resources first (Python 3.9+)
        import importlib.resources as pkg_resources

        return (pkg_resources.files("webquiz") / filename).read_text(encoding="utf-8")
    except (ImportError, AttributeError):
        # Fallback to pkg_resources for older Python versions
        import pkg_resources

        return pkg_resources.resource_string("webquiz", filename).decode("utf-8")


def copy_resource(filename: str, dst_dir: Path):
    dst_dir.mkdir(parents=True, exist_ok=True)

    dst_file = dst_dir / Path(filename).name

    if dst_file.exists():
        return

    with resources.as_file(resources.files("webquiz") / filename) as src:
        shutil.copy2(src, dst_file)


# Pages built from frontend/ (React + antd) by `npm run build`; PyInstaller and the wheel ship them
UI_DIR = Path(str(resources.files("webquiz") / "ui"))
UI_DATA_MARKER = "<!--WEBQUIZ_DATA-->"
UI_PAGES = ["admin.html", "quiz.html"]


def inject_page_data(template: str, data: dict) -> str:
    """Put `data` into a built frontend page as window.__WEBQUIZ__ (in place of UI_DATA_MARKER)."""
    # "<" is escaped so data can never close the script tag
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return template.replace(UI_DATA_MARKER, f"<script>window.__WEBQUIZ__ = {payload};</script>")


def render_ui_page(template: Optional[str], data: dict) -> web.Response:
    """Render a built frontend page with its data injected as window.__WEBQUIZ__.

    Args:
        template: Built HTML from webquiz/ui/, or None when the frontend is not built
        data: JSON-serializable page data

    Returns:
        HTML response, or 503 with build instructions when the page is missing
    """
    if template is None:
        return web.Response(
            text="<h1>Frontend is not built</h1><p>Run <code>npm ci && npm run build</code> in <code>frontend/</code>.</p>",
            content_type="text/html",
            status=503,
        )
    return web.Response(
        text=inject_page_data(template, data), content_type="text/html", headers={"Cache-Control": "no-cache"}
    )


def get_package_version() -> str:
    """Get the webquiz package version.

    Returns:
        Package version string or "unknown" if version cannot be determined
    """
    try:
        return package_version
    except Exception as e:
        logger.exception(f"Failed to retrieve package version: {e}")
        return "unknown"


def get_file_version() -> str:
    """Read the webquiz package version directly from the __init__.py file.

    The file is parsed, not executed, to find the __version__ string, detecting if
    the package was updated while the server is running.

    Returns:
        Package version string from file or "unknown" if cannot be read
    """
    try:
        import importlib.resources as pkg_resources

        # Get the path to the webquiz package's __init__.py
        init_file = pkg_resources.files("webquiz") / "__init__.py"
        content = init_file.read_text(encoding="utf-8")

        match = re.search(r"""^__version__\s*=\s*["']([^"']+)["']""", content, re.MULTILINE)
        return match.group(1) if match else "unknown"
    except Exception as e:
        logger.debug(f"Failed to read version from file: {e}")
        return "unknown"


def ensure_directory_exists(path: str) -> str:
    """Create directory if it doesn't exist and return the path.

    Args:
        path: Directory path to create

    Returns:
        The same path that was passed in
    """
    os.makedirs(path, exist_ok=True)
    return path


#: Question points may carry at most this many decimal places
POINTS_DECIMAL_PLACES = 2


def normalize_points(value) -> float:
    """Round a points value to POINTS_DECIMAL_PLACES, returning an int when whole.

    Points can be decimals (e.g. 0.5, 1.25), so sums of them accumulate binary
    floating point error: 0.1 + 0.2 would otherwise be reported as
    0.30000000000000004. Rounding keeps scores exact to two decimals, and whole
    values stay ints so they serialize as `3` rather than `3.0`.

    Args:
        value: A points value or a sum of them

    Returns:
        int if the rounded value is whole, otherwise float
    """
    rounded = round(float(value), POINTS_DECIMAL_PLACES)
    if rounded == int(rounded):
        return int(rounded)
    return rounded


def sum_points(values) -> float:
    """Sum points values and normalize the result.

    Args:
        values: Iterable of points values

    Returns:
        Normalized sum (int when whole, otherwise float rounded to 2 decimals)
    """
    return normalize_points(sum(values))


def log_startup_environment(config: WebQuizConfig):
    """Log important environment information at startup for troubleshooting.

    Logs system info, Python version, package versions, server configuration,
    and other useful debugging information to help diagnose issues.

    Args:
        config: WebQuizConfig object with server configuration
    """
    import sys
    import aiohttp

    logger.info("=" * 60)
    logger.info("WebQuiz Server Starting - Environment Information")
    logger.info("=" * 60)

    # WebQuiz version
    logger.info(f"WebQuiz version: {get_package_version()}")

    # Python information
    logger.info(f"Python version: {sys.version}")
    logger.info(f"Python executable: {sys.executable}")

    # Platform and OS information
    logger.info(f"Platform: {platform.platform()}")
    logger.info(f"OS: {platform.system()} {platform.release()}")
    logger.info(f"Machine: {platform.machine()}")
    logger.info(f"Processor: {platform.processor() or 'Unknown'}")

    # Key dependency versions
    logger.info(f"aiohttp version: {aiohttp.__version__}")
    try:
        import yaml as yaml_module

        logger.info(f"PyYAML version: {yaml_module.__version__}")
    except (ImportError, AttributeError):
        pass

    # Working directory and paths
    logger.info(f"Working directory: {os.getcwd()}")
    logger.info(f"Config file: {config.config_path or 'None (using defaults)'}")

    # Binary mode detection
    is_binary = os.environ.get("WEBQUIZ_IS_BINARY") == "1"
    binary_dir = os.environ.get("WEBQUIZ_BINARY_DIR")
    logger.info(f"Running as binary: {is_binary}")
    if binary_dir:
        logger.info(f"Binary directory: {binary_dir}")

    # Server configuration
    logger.info("-" * 40)
    logger.info("Server Configuration:")
    logger.info(f"  Host: {config.server.host}")
    logger.info(f"  Port: {config.server.port}")

    # Path configuration
    logger.info("Path Configuration:")
    logger.info(f"  Quizzes directory: {config.paths.quizzes_dir}")
    logger.info(f"  Archive directory: {config.paths.archive_dir}")
    logger.info(f"  Static directory: {config.paths.static_dir}")

    # Admin configuration (without exposing master key)
    logger.info("Admin Configuration:")
    logger.info(f"  Master key set: {bool(config.admin.master_key)}")
    logger.info(f"  Trusted IPs: {config.admin.trusted_ips}")

    # Registration configuration
    logger.info("Registration Configuration:")
    logger.info(f"  Approval required: {config.registration.approve}")
    logger.info(
        f"  Username label: {config.registration.username_label or get_translations(config.language)['username_label']}"
    )
    logger.info(f"  Custom fields: {config.registration.fields}")

    # CSV configuration
    logger.info(
        f"Extra answers-with-users CSV (per-answer + user info): {config.extra_answers_with_users_csv}"
    )
    logger.info(f"Question navigation without skipping: {config.question_navigation}")

    # Tunnel configuration
    if config.tunnel.server:
        logger.info("Tunnel Configuration:")
        logger.info(f"  Server: {config.tunnel.server}")
        logger.info(f"  Public key path: {config.tunnel.public_key}")
        logger.info(f"  Private key path: {config.tunnel.private_key}")
        if config.tunnel.socket_name:
            logger.info(f"  Socket name: {config.tunnel.socket_name}")

    # Network interfaces
    try:
        interfaces = get_network_interfaces(include_ipv6=config.server.include_ipv6)
        if interfaces:
            logger.info(f"Network interfaces: {', '.join(interfaces)}")
        else:
            logger.info("Network interfaces: No non-loopback interfaces found")
    except Exception as e:
        logger.info(f"Network interfaces: Unable to retrieve ({e})")

    # Hostname
    try:
        logger.info(f"Hostname: {socket.gethostname()}")
    except Exception:
        pass

    logger.info("=" * 60)


def get_client_ip(request):
    """Extract client IP address from request, handling proxies.

    Proxy headers are trusted only when the connection itself comes from a
    loopback address: a reverse proxy on the same machine, or the SSH tunnel,
    which forwards public traffic to 127.0.0.1. A client connecting directly
    over the network cannot fake its address with headers.

    From X-Forwarded-For the LAST entry is used: a proxy appends the address
    it saw, while earlier entries may come from the client
    (e.g. nginx `$proxy_add_x_forwarded_for`).

    Args:
        request: aiohttp request object

    Returns:
        Client IP address as string, defaults to "127.0.0.1"
    """
    client_ip = request.remote or "127.0.0.1"
    if not is_loopback_address(client_ip):
        return client_ip

    forwarded_for = request.headers.get("X-Forwarded-For", "")
    forwarded_ips = [ip.strip() for ip in forwarded_for.split(",") if ip.strip()]
    if forwarded_ips:
        return forwarded_ips[-1]
    if request.headers.get("X-Real-IP", "").strip():
        return request.headers["X-Real-IP"].strip()
    return client_ip


def is_loopback_address(ip_str: str) -> bool:
    """Check if an IP address is a loopback address.

    Uses the ipaddress module to properly check the entire loopback range
    (127.0.0.0/8 for IPv4 and ::1 for IPv6).

    Args:
        ip_str: IP address string to check

    Returns:
        True if the address is loopback or invalid, False otherwise
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_loopback
    except ValueError:
        # Invalid IP addresses are treated as loopback (excluded) for safety
        return True


def normalize_url(url: str) -> str:
    """Normalize URL by removing default port 80.

    Args:
        url: The URL to normalize

    Returns:
        URL with :80/ removed if present
    """
    return url.replace(":80/", "/")


def get_network_interfaces(include_ipv6=False):
    """Get all network interfaces and their IP addresses.

    Returns list of non-localhost IP addresses available on the system.
    Excludes all loopback addresses (127.0.0.0/8 and ::1).

    Args:
        include_ipv6: If True, include IPv6 addresses. Default is False.

    Returns:
        List of IP address strings (excludes loopback addresses)
    """
    interfaces = []
    # Get hostname
    hostname = socket.gethostname()

    # Get all IP addresses associated with the hostname
    ip_addresses = socket.getaddrinfo(hostname, None, socket.AF_INET)
    for ip_info in ip_addresses:
        ip = ip_info[4][0]
        if not is_loopback_address(ip):
            interfaces.append(ip)

    # Also try to get more interface info on Unix systems
    if platform.system() != "Windows":
        try:
            result = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                ips = result.stdout.strip().split()
                for ip in ips:
                    if ip not in interfaces and not is_loopback_address(ip):
                        interfaces.append(ip)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
            pass

    # Filter out IPv6 addresses if not included
    if not include_ipv6:
        interfaces = [ip for ip in interfaces if ":" not in ip]

    return list(set(interfaces))  # Remove duplicates


def get_route_ip():
    """The local address the computer reaches other networks through (the default route), or None.

    A UDP socket "connected" to a public address only picks the route, nothing is sent.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return probe.getsockname()[0]
    except OSError:
        return None


def pick_projector_ip(ips, route_ip):
    """One address for the projector page out of all interfaces.

    The default route address when it is one of them; otherwise a private network in the order
    192.168.x.x, 10.x.x.x, 172.16-31.x.x (virtual adapters of Hyper-V, WSL or Docker usually
    take 172.x), then anything else. None without addresses.
    """
    if not ips:
        return None
    if route_ip in ips:
        return route_ip

    def rank(ip):
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return 4
        for index, network in enumerate(("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
            if address in ipaddress.ip_network(network):
                return index
        return 3

    return sorted(ips, key=lambda ip: (rank(ip), ip))[0]


def admin_auth_required(func):
    """Decorator to require session cookie authentication for admin endpoints.

    Restricts access to local/private networks only.
    Bypasses authentication for requests from trusted IPs.
    Requires valid session cookie (obtained via /api/admin/auth).

    Args:
        func: Async function to wrap

    Returns:
        Wrapped function with authentication check
    """

    async def wrapper(self, request):

        # Get client IP
        client_ip = get_client_ip(request)

        # Check if IP is from local/private network
        try:
            ip_obj = ipaddress.ip_address(client_ip)
            if not ip_obj.is_private:
                return web.json_response({"error": self.translations["server_access_denied_local"]}, status=403)
        except ValueError:
            # Invalid IP format - deny access
            return web.json_response({"error": self.translations["server_access_denied_ip"]}, status=403)

        # Check if it's in trusted list (bypass authentication)
        if hasattr(self, "admin_config") and client_ip in self.admin_config.trusted_ips:
            return await func(self, request)

        # Check if master key is configured
        if not self.master_key:
            return web.json_response({"error": self._t("admin_disabled")}, status=403)

        # Check for valid session cookie
        session_token = request.cookies.get("admin_session")
        if session_token and hasattr(self, "admin_sessions") and session_token in self.admin_sessions:
            return await func(self, request)

        return web.json_response({"error": self.translations["server_invalid_session"]}, status=401)

    return wrapper


def local_network_only(func):
    """Decorator to restrict access to local/private networks only.

    Automatically detects private IP addresses (RFC 1918) and blocks public IPs.
    Private ranges: 127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16
    Also supports IPv6 private ranges (::1, fc00::/7, fe80::/10).

    Args:
        func: Async function to wrap

    Returns:
        Wrapped function with network check
    """

    async def wrapper(self, request):
        client_ip = get_client_ip(request)

        try:
            ip_obj = ipaddress.ip_address(client_ip)

            # Check if IP is private/local
            if not ip_obj.is_private:
                return web.json_response({"error": self.translations["server_access_denied_local"]}, status=403)
        except ValueError:
            # Invalid IP format - deny access
            return web.json_response({"error": self.translations["server_access_denied_ip"]}, status=403)

        return await func(self, request)

    return wrapper


@web.middleware
async def error_middleware(request, handler):
    """Global error handling middleware.

    Catches all unexpected exceptions, logs them with full traceback, and returns 500 error.
    Allows HTTPException to pass through for proper HTTP status codes.

    Args:
        request: aiohttp request object
        handler: Request handler function

    Returns:
        Response from handler or formatted error response
    """
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as e:
        logger.exception(
            f"Error handling {request.method} {request.path} from {request.remote}: {type(e).__name__}: {e}"
        )
        return web.json_response({"error": str(e)}, status=500)
