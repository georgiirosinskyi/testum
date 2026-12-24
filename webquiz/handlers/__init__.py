"""HTTP handlers, one module per area.

A handler is a function ``handler(server, request)``; ``register(app, server)`` of the module adds its routes
(create_app calls it for every module of ``server.HANDLER_MODULES``).
"""
