"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from db_create import initialize_database
from datetime import datetime

HERE = Path(__file__).resolve().parent


@contextmanager
def connect(request):
    """Use with connect(request) as db to save changes and close the connection."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_app(database_path="social.db"):
    # Initialization waits until the server or TestClient starts this app.
    # Importing this module does not open the normal database.
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    def pretty_time(text):
        d = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        v = datetime.strftime(d, "%b-%d-%Y-%I-%M-%p")
        return v
    templates.env.filters["pretty_time"] = pretty_time
         

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # Add the five HTML routes here, before return app.
    # Use connect(request) whenever a route needs the database.
    # Use templates.TemplateResponse to render your HTML files.

    @app.get("/create_message", response_class=HTMLResponse)
    def create_message(request: Request):
        return templates.TemplateResponse(request, "create_message.html")

    @app.get("/create_user", response_class=HTMLResponse)
    def create_user(request: Request):
        return templates.TemplateResponse(request, "create_user.html")

    @app.get("/login", response_class=HTMLResponse)
    def login(request: Request):
        return templates.TemplateResponse(request, "login.html")

    @app.get("/logout", response_class=HTMLResponse)
    def logout(request: Request):
        return templates.TemplateResponse(request, "logout.html")

    @app.get("/", response_class=HTMLResponse)
    def home(request:Request):
        with connect(request) as db:
            rows = db.execute("""
                SELECT username, age, message, messages.id, created_at
                FROM users
                JOIN messages ON messages.sender_id = users.id
                ORDER BY created_at DESC

                """).fetchall()
        return templates.TemplateResponse(request, "index.html", context = {"messages": rows})

    return app


app = create_app()
