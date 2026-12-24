import secrets
from flask import Flask, redirect, render_template_string, request, session, url_for

from app.config import AUTH_ENABLED, AUTH_PASSWORD, AUTH_SECRET_KEY, AUTH_USERNAME

_LOGIN_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Thrumsense — Sign In</title>
  <style>
    body { background:#0B1220; color:#E6EDF7; font-family:Inter,system-ui,sans-serif; display:flex; align-items:center; justify-content:center; height:100vh; margin:0; }
    .card { background:#111A2E; border:1px solid #22304F; border-radius:12px; padding:32px; width:340px; }
    h2 { margin:0 0 8px; color:#2DD4BF; }
    p { margin:0 0 20px; color:#8FA1BF; font-size:14px; }
    label { display:block; font-size:13px; margin-bottom:6px; color:#8FA1BF; }
    input { width:100%; box-sizing:border-box; padding:10px; margin-bottom:16px; border-radius:6px; border:1px solid #22304F; background:#16223B; color:#E6EDF7; }
    button { width:100%; padding:10px; border:none; border-radius:6px; background:#2DD4BF; color:#0B1220; font-weight:700; cursor:pointer; }
    .err { color:#F87171; font-size:13px; margin-bottom:12px; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Thrumsense</h2>
    <p>Sign in to access the IoT Control Room</p>
    {% if error %}<div class="err">{{ error }}</div>{% endif %}
    <form method="post">
      <label>Username</label>
      <input name="username" autocomplete="username" required />
      <label>Password</label>
      <input name="password" type="password" autocomplete="current-password" required />
      <button type="submit">Sign In</button>
    </form>
  </div>
</body>
</html>
"""


def init_auth(server: Flask, enabled: bool | None = None) -> None:
    """Attach optional session-based authentication routes and guard to the Dash Flask server."""
    is_enabled = AUTH_ENABLED if enabled is None else enabled
    if not is_enabled:
        return

    server.secret_key = AUTH_SECRET_KEY

    @server.route("/login", methods=["GET", "POST"])
    def login():
        error = None
        if request.method == "POST":
            user = request.form.get("username", "")
            pw = request.form.get("password", "")
            if secrets.compare_digest(user, AUTH_USERNAME) and secrets.compare_digest(pw, AUTH_PASSWORD):
                session["authenticated"] = True
                session["username"] = user
                return redirect("/")
            error = "Invalid username or password."
        return render_template_string(_LOGIN_HTML, error=error)

    @server.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @server.before_request
    def require_login():
        if request.path.startswith("/login") or request.path.startswith("/assets/"):
            return None
        if not session.get("authenticated"):
            return redirect(url_for("login"))
        return None
