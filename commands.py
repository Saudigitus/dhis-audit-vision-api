from core.auth.schemas import UserCreate
from core.auth.crud import create, get_by_username
import typer
from core.db.session import SessionLocal
from core.audit.audit import AuditProcess
import os
from core.common.logs import setup_logging, get_logger, log_exception
from dotenv import load_dotenv
load_dotenv()  # Carrega as variáveis de ambiente do arquivo .env

setup_logging()
logger = get_logger(__name__)

app = typer.Typer(invoke_without_command=False)


@app.command("start-audit")
def start_audit():
    """Start the audit process"""
    try:
        audit_process = AuditProcess()
        audit_process.run()
        logger.info("Audit process completed successfully")
        typer.echo("Audit process completed successfully")
    except Exception as e:
        log_exception(logger, f"Error during audit process: {e}")
        typer.echo(f"Error during audit process: {e}")


@app.command("seed-superuser")
def seed_superuser():
    """Seed the database with a default superuser"""
    db = SessionLocal()
    try:
        if get_by_username(db, "admin"):
            logger.info("Superuser already exists.")
            typer.echo("Superuser already exists.")
            return
        user = create(db, UserCreate(
            username=os.getenv("ADMIN_USERNAME"),
            email=os.getenv("ADMIN_EMAIL"),
            password=os.getenv("ADMIN_PASSWORD"),
            is_superuser=True,
        ))
        logger.info("Superuser created: %s / %s", user.username, user.email)
        typer.echo(f"Superuser created: {user.username} / {user.email}")
    except Exception as e:
        log_exception(logger, f"Error seeding superuser: {e}")
        typer.echo(f"Error seeding superuser: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    app()
