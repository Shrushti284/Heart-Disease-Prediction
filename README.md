# Heart Disease Prediction System

A Django and Scikit-learn web application for predicting heart disease risk from 13 clinical parameters, managing patients and doctors, and tracking prediction history.

## Features

- **Patient Portal**
  - Registration, login, logout, profile view/edit, and password change
  - Heart disease risk prediction form using 13 clinical features
  - Prediction result view showing **Model Test Accuracy** separately from **Prediction Confidence**, plus recommended approved doctors in the patient's city
  - Search approved doctors by Name, Specialist Type, or City
  - Prediction history and feedback submission
- **Doctor Portal**
  - Doctor registration (requires admin approval before login)
  - Profile management and password change
  - View patient prediction logs filtered by locality
- **Admin Dashboard**
  - Dedicated admin login and summary counts (doctors, patients, feedback, predictions)
  - Approve, withdraw approval, add, edit, and delete doctors
  - Manage patients, feedback, and prediction logs
  - Optional dataset management via Django Admin (`Admin_Helath_CSV`), with automatic fallback to the bundled `Machine_Learning/heart.csv`

## Technology Stack

- **Backend:** Python 3.11+, Django 5.2, Django REST Framework
- **Machine Learning:** Scikit-learn (`GradientBoostingClassifier`), Pandas, NumPy
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap, DataTables
- **Database:** SQLite3

## Machine Learning Pipeline

- **Dataset:** `Machine_Learning/heart.csv` (303 records, 13 features + `target`)
- **Feature Order:**
  `age`, `sex`, `cp`, `trestbps`, `chol`, `fbs`, `restecg`, `thalach`, `exang`, `oldpeak`, `slope`, `ca`, `thal`
- **Encoding:** `sex` is encoded as `Male = 1`, `Female = 0`; `target` is `0` (healthy) or `1` (heart disease risk).
- **Model:** `GradientBoostingClassifier(n_estimators=100, learning_rate=1.0, max_depth=1, random_state=0)` trained on an 80/20 `train_test_split(..., random_state=0)`.
- **Dataset Resolution:** Loads the latest valid `Admin_Helath_CSV` file from the database if present on disk, and automatically falls back to `Machine_Learning/heart.csv` on fresh installations.

## Fresh Installation & Setup

1. **Clone the repository and enter the project directory:**
   ```bash
   git clone <your-repo-url>
   cd Heart-Disease-Prediction-System-main
   ```

2. **Create and activate a virtual environment:**
   - Windows (PowerShell):
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Apply database migrations:**
   ```bash
   python manage.py migrate
   ```

5. **(Optional) Seed the bundled dataset into Django Admin (`Admin_Helath_CSV`):**
   ```bash
   python manage.py seed_dataset
   ```
   *(Predictions also work automatically via `Machine_Learning/heart.csv` even if this command is skipped.)*

6. **Create a superuser for Admin access:**
   ```bash
   python manage.py createsuperuser
   ```

7. **Run the development server:**
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser.

## Production Environment Variables

When deploying with `DJANGO_DEBUG=False`, configure:

- `DJANGO_DEBUG=False`
- `DJANGO_SECRET_KEY=<strong-random-secret-key>`
- `DJANGO_ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com`

## Verification Commands

```bash
python manage.py check
python manage.py makemigrations --check
python manage.py showmigrations
python manage.py test
```
