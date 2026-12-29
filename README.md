# Inventory Management System

A manufacturing inventory management application with plant-level workflows, dashboards, analytics, and reporting.

## Application Preview
    - Dashboard
    ![Inventory Management System Dashboard](Screenshots/dashboard.jpeg)

## Technology

- Frontend: React and Vite
- Backend: Python and FastAPI
- Database: PostgreSQL with SQLAlchemy
- Data processing: Pandas

## Run the frontend

1. Install Node.js 18 or later.
2. Run `npm install`.
3. Run `npm run dev` and open the URL printed by Vite.

## Run the backend

From `backend/`, install the packages in `requirements.txt` and start the FastAPI application with Uvicorn. Configure `DATABASE_URL` for the existing PostgreSQL database before starting the backend.

`backend/.env.example` shows the planned `inventory_db` connection value for a separately configured database. The checked-in application configuration continues using the existing database connection until its database is deliberately renamed.

## Local portfolio demo

The dashboard opens as **Samiksha Jagdale — Plant Manager**. The demo session endpoint is disabled by default in `.env.example`; the ignored local `backend/.env` enables it for this machine. It accepts loopback requests and issues a standard JWT-backed Plant Manager session, so the existing backend RBAC checks remain active. Do not enable this mode on a publicly reachable backend.
