from flask import Flask, jsonify


def create_app():
    app = Flask(__name__)

    @app.get("/")
    def dashboard():
        return "<h1>SENTINEL</h1><p>Platform initialized.</p>"

    @app.get("/api/health")
    def health():
        return jsonify(
            status="operational",
            application="SENTINEL",
            version="0.1.0"
        )

    return app
