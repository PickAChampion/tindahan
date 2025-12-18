# Tindahan Ni Galve
- Tindahan ni Galve – a small student-run retail food business inside Xavier University, mainly serving students in the school hall. It represents student entrepreneurship by providing food and essentials while helping student owners gain business experience.

- **Mission:** To provide a user-friendly website that connects Xavier University students with student-run food vendors, enabling online storefronts, ordering, and simple vendor management without handling food preparation or delivery.
- **Vision:** To be the first students that implemented an operated retail network on campus, showcasing efficient and technology-driven management.

- **Nature of Business:** Retail food and essentials with a focus on convenience, affordability, and quick service.

**Products & Services:**
- **Products:** Snacks, drinks, instant noodles, groceries, school supplies, sandwiches/meals
- **Services:** pre-orders, campus delivery, event meal prep

**FUNCTIONAL AREAS**
- Inventory Management: This function tracks product stock levels, alerts staff to low-stock items, and can even facilitate automatic reorders. The basic operation involves monitoring product stocks.
- Sales Processing: The system handles Point-of-Sale (POS) transactions, generates receipts, and processes payments. This is supported by the cashier/store clerk who handles sales transactions.
- Customer Management: This function includes sending customer reminders and maintaining a record of their purchase history.
- Financial Reporting: The application can generate daily and weekly sales and profit reports, as well as analyze expenses. The finance department manages budgets, expenses, and revenues, with a Finance Officer handling financial records and reporting.
- User Management: The system provides role-based access for staff to ensure secure handling of data.

## Setup
- Create virtual environment for python
" python -m venv venv "
-- Activate it: Activate it:
Windows:
venv\Scripts\activate

macOS/Linux:
source venv/bin/activate

Sample:
![alt text](image.png)

**Install Dependencies**
- Flask — the web framework
- Flask-PyMongo — for MongoDB connection
- python-dotenv — for environment variables
- pymongo — MongoDB driver (installed automatically by Flask-PyMongo, but good to ensure)

" pip install Flask Flask-PyMongo python-dotenv "

**Run Flask**
- flask run or python3 app.py

### Flask Documentation
 - https://flask.palletsprojects.com/en/stable/tutorial/factory/

