"""Server setup is supplied. Add your routes inside create_app."""
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import sqlite3
from fastapi import FastAPI, Request, Form, status
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse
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

def owned_post(request, message_id):
    """Return the post row only if the logged-in user owns it, else None."""
    user_id = request.cookies.get("user_id")
    if user_id is None:
        return None                      # not logged in
    with connect(request) as db:
        row = db.execute(
            "SELECT id, sender_id, message FROM messages WHERE id = ?",
            (message_id,),
        ).fetchone()
    if row is None:
        return None                      # post doesn't exist
    if row["sender_id"] != int(user_id): # checks if a post belongs to current logged user for purposes of editing and deletion
        return None
    return row

def current_user(request):
    user_id = request.cookies.get("user_id")
    if user_id is None:
        return None
    with connect(request) as db:
        return db.execute("SELECT id, username FROM users WHERE id = ?",
                          (user_id,)).fetchone()
    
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


    @app.get("/reply/{message_id}", response_class=HTMLResponse)
    def reply_form(request: Request, message_id: int):
        user = current_user(request)
        if user is None:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        with connect(request) as db:
            post = db.execute(
                """
                SELECT username, age, message, messages.id, created_at, edited, parent_id, reply_to
                FROM users
                JOIN messages ON messages.sender_id = users.id
                WHERE messages.id = ?
                """,
                (message_id,),
            ).fetchone()
        if post is None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        return templates.TemplateResponse(request, "reply.html",
            context={"post": post, "user": user})


    @app.post("/reply/{message_id}")
    def reply_submit(request: Request, message_id: int, message: str = Form(...)):
        user = current_user(request)
        if user is None:                       # ← logged-in check, NOT ownership
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
        with connect(request) as db:
            parent = db.execute(
                "SELECT username FROM users JOIN messages ON messages.sender_id = users.id "
                "WHERE messages.id = ?",
                (message_id,),
            ).fetchone()
            if parent is None:                 # post being replied to must exist
                return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
            db.execute(
                "INSERT INTO messages (sender_id, message, parent_id, reply_to) VALUES (?, ?, ?, ?)",
                (user["id"], message, message_id, parent["username"]),
            )
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    
    @app.post("/delete/{message_id}")
    def delete_message(request: Request, message_id: int):
        if owned_post(request, message_id) is None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        with connect(request) as db:
            db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


    @app.get("/edit/{message_id}", response_class=HTMLResponse)
    def edit_form(request: Request, message_id: int):
        row = owned_post(request, message_id)
        if row is None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        return templates.TemplateResponse(request, "edit_message.html",
                                        context={"message": row})


    @app.post("/edit/{message_id}")
    def edit_submit(request: Request, message_id: int, message: str = Form(...)):
        if owned_post(request, message_id) is None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        with connect(request) as db:
            db.execute(
                "UPDATE messages SET message = ?, edited = 1 WHERE id = ?",
                (message, message_id),
            )
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    @app.get("/search", response_class=HTMLResponse)
    def search(request: Request):
            return templates.TemplateResponse(request, "index.html")

    @app.post("/search")
    def search(request: Request, search: str = Form("")):
        if not search:
            return templates.TemplateResponse(
                request,
                "index.html",
                context={"error": "You did not enter anything into the search bar", "user": current_user(request)},
                )
        with connect(request) as db:
            rows = db.execute(
                """
                SELECT username, age, message, messages.id, created_at, edited
                FROM users
                JOIN messages ON messages.sender_id = users.id
                WHERE message LIKE ?
                ORDER BY created_at DESC
                """,
                ("%" + search + "%",),
            ).fetchall()
        return templates.TemplateResponse(
            request,
            "index.html",
            context={"messages": rows, "query": search, "user": current_user(request)},
        )
        

    @app.get("/create_message", response_class=HTMLResponse)
    def create_message(request: Request):
        return templates.TemplateResponse(request, "create_message.html",
                                          context= {"user": current_user(request)}
                                          )
    
    @app.post("/create_message")
    def create_message_submit(
        request: Request,
        message: str = Form ("")
    ):
    # check 1: must be logged in, or reject
        user = current_user(request)
        if user is None:
            return templates.TemplateResponse(
                request,
                "create_message.html",
                context={"error": "You are not logged in."},
                )
        with connect(request) as db:
            db.execute(
                "INSERT INTO messages (sender_id, message) VALUES (?, ?)",
                (user["id"], message),
            )

        # after saving, redirect Home so a refresh won't re-post
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
            

    @app.get("/create_user", response_class=HTMLResponse)
    def create_user(request: Request):
        return templates.TemplateResponse(request, "create_user.html")

    @app.post("/create_user")
    def create_user_submit(
        request: Request,
        username: str = Form(""),
        age: int = Form(""),
        password: str = Form(""),
        confirm: str = Form(""),
    ):
        if not username.strip():
            return templates.TemplateResponse(
                request, "create_user.html",
                context={"error": "Enter a username."},
            )
        
        if not password:
            return templates.TemplateResponse(
                request, "create_user.html",
                context={"error": "Enter a password."},
            )
        
        if password != confirm:
            return templates.TemplateResponse(
                request,
                "create_user.html",
                context={"error": "Passwords don't match — try again."},
            )
        
        if not confirm:
            return templates.TemplateResponse(
                request,
                "create_user.html",
                context={"error": "Confirm your password."},
            )
        
        if age < 18:
            return templates.TemplateResponse(
                request,
                "create_user.html",
                context={"error": "Must be 18 years or older to register."},
            )
        
        with connect(request) as db:
            # check 2: is the username already taken? (ask before inserting)
            existing = db.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if existing is not None:
                return templates.TemplateResponse(
                    request,
                    "create_user.html",
                    context={"error": "That username is taken — log in or choose a different username instead."},
                )

            # both checks passed: create the account
            db.execute(
                "INSERT INTO users (username, age, password) VALUES (?, ?, ?)",
                (username, age, password),
            )
        # account made — send them to log in
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
   
    @app.get("/login", response_class=HTMLResponse)
    def login(request: Request):
        return templates.TemplateResponse(request, "login.html")
    
    @app.post("/login")
    def login_submit(
        request: Request,
        username: str = Form(""),
        password: str = Form(""),
    ):
        if not username.strip():
            return templates.TemplateResponse(
                request, "login.html",
                context={"error": "Enter a username."},
            )
        
        if not password:
            return templates.TemplateResponse(
                request, "login.html",
                context={"error": "Enter a password."},
            )
    
        with connect(request) as db:
            row = db.execute(
                "SELECT id, username FROM users WHERE username = ? AND password = ?",
                (username, password),
            ).fetchone()
        if row is None:
            return templates.TemplateResponse(
                request,
                "login.html",
                context={"error": "Login failed — check your username and password."},
            )
        response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        response.set_cookie("user_id", str(row["id"]))
        return response

    @app.get("/logout", response_class=HTMLResponse)
    def logout(request: Request):
        if request.cookies.get("user_id") is None:
            return templates.TemplateResponse(
                request,
                "logout.html",
                context={"error": "You are already logged out.", "user": None},
            )
        response = templates.TemplateResponse(request, "logout.html")        
        response.delete_cookie("user_id")
        return response


    @app.get("/", response_class=HTMLResponse)
    def home(request:Request):
        with connect(request) as db:
            rows = db.execute("""
                SELECT username, age, message, messages.id, created_at, edited, parent_id, reply_to
                FROM users
                JOIN messages ON messages.sender_id = users.id
                ORDER BY created_at DESC

                """).fetchall()
        return templates.TemplateResponse(request, "index.html", context = {"messages": rows, "user": current_user(request)})

    return app


app = create_app()
