"""Session authentication and role guards for custom BookLens accounts."""

from functools import wraps

from flask import jsonify, session


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify(error="Authentication required"), 401
        return view(*args, **kwargs)

    return wrapped


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                return jsonify(error="You do not have permission to perform this action"), 403
            return view(*args, **kwargs)

        return wrapped

    return decorate


admin_required = roles_required("admin")
student_or_admin_required = roles_required("admin", "student")
