import math
from pathlib import Path

import pandas as pd
from django.conf import settings
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import train_test_split

from .models import Admin_Helath_CSV

FEATURE_COLUMNS = [
    'age',
    'sex',
    'cp',
    'trestbps',
    'chol',
    'fbs',
    'restecg',
    'thalach',
    'exang',
    'oldpeak',
    'slope',
    'ca',
    'thal',
]
TARGET_COLUMN = 'target'
REQUIRED_COLUMNS = FEATURE_COLUMNS + [TARGET_COLUMN]

FLOAT_FEATURES = {'oldpeak'}

FEATURE_ALIASES = {
    'chol': ('chol', 'chole'),
    'oldpeak': ('oldpeak', 'old_peak'),
}


def parse_sex_value(raw_value):
    """Normalize sex input to UCI encoding: Male=1, Female=0."""
    cleaned = str(raw_value).strip().lower()
    if cleaned in {'1', 'male', 'm'}:
        return 1
    if cleaned in {'0', 'female', 'f'}:
        return 0
    raise ValueError("Invalid value for sex. Expected Male (1) or Female (0).")


def parse_heart_inputs(post_data):
    """Extract and validate the 13 heart disease features in exact model order."""
    parsed = []
    for feature in FEATURE_COLUMNS:
        candidates = FEATURE_ALIASES.get(feature, (feature,))
        raw_value = None
        for key in candidates:
            if key in post_data and str(post_data.get(key, '')).strip() != '':
                raw_value = str(post_data.get(key)).strip()
                break

        if raw_value is None:
            raise ValueError(f"Missing required field: {feature}")

        if feature == 'sex':
            parsed.append(parse_sex_value(raw_value))
            continue

        if feature in FLOAT_FEATURES:
            try:
                value = float(raw_value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid numeric value for {feature}.") from exc
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid value for {feature}.")
            parsed.append(value)
            continue

        try:
            numeric = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid integer value for {feature}.") from exc

        if not math.isfinite(numeric) or not numeric.is_integer():
            raise ValueError(f"Field {feature} must be a whole number.")

        int_val = int(numeric)
        if feature in {'age', 'trestbps', 'chol', 'thalach'} and int_val <= 0:
            raise ValueError(f"Field {feature} must be greater than zero.")
        if int_val < 0:
            raise ValueError(f"Field {feature} cannot be negative.")
        if feature in {'fbs', 'exang'} and int_val not in {0, 1}:
            raise ValueError(f"Field {feature} must be 0 or 1.")

        parsed.append(int_val)

    return parsed


def _resolve_dataset_path():
    """Return path to the active Admin_Helath_CSV file, or the bundled heart.csv."""
    try:
        records = Admin_Helath_CSV.objects.order_by('-id')
        for record in records:
            if record.csv_file:
                try:
                    file_path = Path(record.csv_file.path)
                except (ValueError, NotImplementedError):
                    continue
                if file_path.is_file():
                    return file_path
    except Exception:
        # Fall back to bundled dataset if DB is uninitialized or unavailable.
        pass

    bundled_path = Path(settings.BASE_DIR) / 'Machine_Learning' / 'heart.csv'
    if bundled_path.is_file():
        return bundled_path

    raise FileNotFoundError(
        "Heart disease dataset CSV file could not be found in database media or Machine_Learning/heart.csv."
    )


def load_heart_dataset(csv_path=None):
    """Load and validate the heart disease dataset DataFrame."""
    path = Path(csv_path) if csv_path else _resolve_dataset_path()
    df = pd.read_csv(path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {', '.join(missing)}")

    df = df[REQUIRED_COLUMNS].copy()
    for col in REQUIRED_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df.dropna(subset=REQUIRED_COLUMNS)
    if df.empty:
        raise ValueError("Dataset contains no valid rows after cleaning.")
    return df


def train_and_predict(list_data, dataset_df=None):
    """
    Train GradientBoostingClassifier on the 13 ordered features and predict.

    Returns:
        tuple: (test_accuracy_percent, predicted_class_int, class_confidence_percent)
    """
    if len(list_data) != len(FEATURE_COLUMNS):
        raise ValueError(f"Expected {len(FEATURE_COLUMNS)} features, got {len(list_data)}.")

    df = dataset_df if dataset_df is not None else load_heart_dataset()
    X = df[FEATURE_COLUMNS]
    y = df[TARGET_COLUMN].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, train_size=0.8, random_state=0
    )
    model = GradientBoostingClassifier(
        n_estimators=100,
        learning_rate=1.0,
        max_depth=1,
        random_state=0,
    )
    model.fit(X_train, y_train)

    test_accuracy = round(float(model.score(X_test, y_test) * 100), 2)
    input_df = pd.DataFrame([list_data], columns=FEATURE_COLUMNS)
    pred_class = int(model.predict(input_df)[0])
    probabilities = model.predict_proba(input_df)[0]
    confidence = round(float(max(probabilities) * 100), 2)

    return test_accuracy, pred_class, confidence
