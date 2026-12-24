// What the browser remembers: the user ID (cookie) and the last registration form.
const REGISTRATION_STORAGE_KEY = "webquiz_registration_data";

export function loadRegistrationData(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(REGISTRATION_STORAGE_KEY) || "null") || {};
  } catch {
    return {};
  }
}

export function saveRegistrationData(data: Record<string, string>) {
  try {
    localStorage.setItem(REGISTRATION_STORAGE_KEY, JSON.stringify(data));
  } catch {
    // Not remembered for the next time; fine
  }
}

export function setCookie(name: string, value: string, days = 30) {
  const expires = new Date(Date.now() + days * 24 * 60 * 60 * 1000);
  document.cookie = `${name}=${value};expires=${expires.toUTCString()};path=/`;
}

export function getCookie(name: string): string | null {
  const match = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${name}=`));
  return match ? match.slice(name.length + 1) : null;
}
