# Inventory Management System

A full-stack, web-based Inventory Management System designed for manufacturing organizations to manage procurement, material receiving, quality inspection, warehouse operations, inventory movement, and financial activities across multiple plants.

The application provides a centralized platform to monitor inventory, manage material transactions, track supplier activities, and generate analytical insights to support better operational decisions.

## Application Preview

### Dashboard

![Inventory Management System Dashboard](dashboard.jpeg)

## Project Overview

The Inventory Management System streamlines the inventory and material management process in a manufacturing environment.

It follows a structured workflow, starting from material procurement and continuing through receiving, quality inspection, warehouse storage, material issuance, finished goods, and dispatch.

The system also provides role-based access, branch-level management, financial tracking, and demand trend-based stock alerts.

## Key Features

- **Dashboard & Analytics:** Provides an overview of inventory activities, operational metrics, and analytical insights.
- **Procurement Management:** Manages purchase requisitions and purchase orders.
- **Gate Entry & GRN:** Handles incoming material records and Goods Receipt Notes.
- **Quality Control:** Supports material inspection and quality approval workflows.
- **Warehouse Management:** Organizes warehouse inventory and tracks stock availability.
- **Inventory Management:** Records stock movements and material transactions.
- **Material Issue:** Manages the issuance of raw materials for production activities.
- **Finished Goods & Dispatch:** Supports finished goods tracking and dispatch operations.
- **Finance Management:** Tracks budgets, supplier invoices, payments, and outstanding balances.
- **Role-Based Access Control:** Provides permissions based on user roles and branch access.
- **Demand Trend-Based Stock Alerts:** Uses data processing and analytical logic to identify inventory trends and potential stock-related issues.

## Business Workflow

The application follows this manufacturing inventory workflow:

**Purchase Requisition → Purchase Order → Gate Entry → Goods Receipt Note (GRN) → Quality Control → Warehouse → Material Issue → Finished Goods → Dispatch**

Each stage helps maintain structured records and improves visibility across the material management process.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React.js, Vite, JavaScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Data Processing | Pandas |
| API | REST APIs |
| Development Tools | VS Code, Git, GitHub, Postman |

## Project Architecture

The application follows a frontend-backend architecture.

- **Frontend:** React provides the user interface and handles user interactions.
- **Backend:** FastAPI handles business logic, API requests, validation, and application operations.
- **Database:** PostgreSQL stores application records and transactional data.
- **ORM:** SQLAlchemy manages communication between the backend and database.
- **Data Processing:** Pandas supports data processing and analytical operations.

The frontend communicates with the backend through REST APIs. The backend processes requests and interacts with the PostgreSQL database.

## Getting Started

### Prerequisites

- Node.js 18 or later
- Python
- PostgreSQL
- Git

### Run the Frontend

1. Clone the repository:

   ```bash
   git clone https://github.com/jagadalesamiksha0605-pixel/Inventory_Management_System.git
   ```

2. Navigate to the project directory:

   ```bash
   cd Inventory_Management_System
   ```

3. Install frontend dependencies:

   ```bash
   npm install
   ```

4. Start the development server:

   ```bash
   npm run dev
   ```

5. Open the local URL displayed in the terminal.

### Run the Backend

1. Navigate to the backend directory:

   ```bash
   cd backend
   ```

2. Create and activate a Python virtual environment.

3. Install the required dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Configure the PostgreSQL database connection using your local environment configuration.

5. Start the FastAPI server:

   ```bash
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

6. Access the API documentation at:

   `http://127.0.0.1:8000/docs`

**Note:** The backend requires a separately configured PostgreSQL database and appropriate local environment variables before it can run.

## Learning & Development

This project provided practical experience in:

- Full-stack application development.
- Building reusable React components.
- Developing REST APIs using FastAPI.
- Database design and SQL operations.
- Integrating frontend applications with backend services.
- Implementing role-based access control.
- Data processing and analytics using Pandas.
- Functional testing, debugging, and documentation.
- Using Generative AI tools to support code refinement and problem-solving.

## Future Enhancements

- QR-based material receiving.
- Enhanced inventory analytics and reporting.
- Further automation of warehouse operations.
- Additional dashboard visualizations.

---

**Developed by Samiksha Jagadale**

GitHub: https://github.com/jagadalesamiksha0605-pixel


