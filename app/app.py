from flask import Flask

app = Flask(__name__)


@app.route("/")
def hello():
    return "<h1>Hello World</h1>"


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
