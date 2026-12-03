# PhishGuard

PhishGuard is a machine learning project for classifying websites as **phishing** or **safe** from URL and webpage characteristics. It includes a Flask interface for CSV predictions, a training pipeline that reads data from MongoDB, and model storage through Amazon S3.

> **Project status:** This repository contains an experimental implementation. Review the implementation notes below before deploying it or relying on its accuracy.

## Contents

- [How it works](#how-it-works)
- [Dataset and input format](#dataset-and-input-format)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Configuration](#configuration)
- [Run the web application](#run-the-web-application)
- [Train a model](#train-a-model)
- [Make predictions](#make-predictions)
- [Run with Docker](#run-with-docker)
- [Implementation notes and limitations](#implementation-notes-and-limitations)
- [Security](#security)

## How it works

### Training

The training pipeline:

1. Connects to MongoDB and exports each collection to `artifacts/<run timestamp>/data_ingestion/`.
2. Checks each input file against `config/training_schema.json`.
3. Merges validated CSV files, trims whitespace, removes exact duplicate rows, replaces `?` with missing values, and imputes missing feature values with the most frequent value.
4. Splits the data into training and test partitions and compares Gaussian Naive Bayes, XGBoost, and Logistic Regression classifiers using five-fold cross-validation on training data.
5. Tunes the selected model using the parameter grid in `config/model.yaml`, oversamples only the training partition for final fitting, evaluates once on the held-out test data, saves a model artifact, and uploads it to S3 as `model.pkl`.

The model represents phishing as class `0` (source label `-1`) and safe as class `1` (source label `1`).

### Prediction

The Flask app serves an upload page at `/predict`. Upload a CSV containing the 30 feature columns described below. The prediction pipeline checks the input schema and numeric feature values, loads `model.pkl` from S3, appends a `Result` column containing `phising` or `safe`, and returns the resulting CSV as a download. Uploads are limited to 16 MiB. The output file is also written to `predictions/predicted_file.csv` and is overwritten by the next prediction.

## Dataset and input format

The checked-in dataset is a tabular phishing websites dataset. The training schema defines **31 columns**: 30 integer feature columns and the `Result` target. The checked-in source CSV has 11,055 rows. The project also includes an example prediction input without the target column at `prediction_artifacts/phisingtest.csv`.

Prediction input must contain these columns (spelling and capitalization must match):

```text
having_IP_Address, URL_Length, Shortining_Service, having_At_Symbol,
double_slash_redirecting, Prefix_Suffix, having_Sub_Domain, SSLfinal_State,
Domain_registeration_length, Favicon, port, HTTPS_token, Request_URL,
URL_of_Anchor, Links_in_tags, SFH, Submitting_to_email, Abnormal_URL,
Redirect, on_mouseover, RightClick, popUpWidnow, Iframe, age_of_domain,
DNSRecord, web_traffic, Page_Rank, Google_Index, Links_pointing_to_page,
Statistical_report
```

Values in the source data are generally categorical indicators such as `-1`, `0`, and `1`. The prediction CSV should omit `Result`; the model adds it. See `config/training_schema.json` and `prediction_artifacts/phisingtest.csv` for the project schema and sample input.

## Project structure

```text
.
├── app.py                         Flask routes for the home, training, and prediction pages
├── config/
│   ├── model.yaml                 Candidate model hyperparameter grids
│   └── training_schema.json       Training file and column schema
├── model.pkl                      Checked-in model artifact
├── notebook implementation/       Dataset exploration notebook and source CSV
├── prediction_artifacts/          Example prediction input
├── predictions/                   Example generated prediction output
├── src/
│   ├── components/                Ingestion, validation, transformation, and training
│   ├── configuration/             MongoDB connection helper
│   ├── data_access/               MongoDB collection export
│   ├── pipeline/                  Training and prediction orchestration
│   └── utils/                     Serialization, S3, YAML, and data helpers
├── static/                        CSS for the upload page
├── templates/                     Flask HTML templates
├── upload_data_to_db/             Source CSV and MongoDB upload notebook
├── DockerFile                     Container build instructions
├── requirements.txt               Python dependencies
└── setup.py                       Local Python package metadata
```

The repository also contains saved logs, notebook checkpoints, bytecode, and generated CSV artifacts from prior runs.

## Requirements

- Python 3.8 is the version used by the Dockerfile. Other Python versions may require dependency adjustments.
- MongoDB access and a `MONGO_DB_URL` environment variable for training/data export.
- AWS credentials and access to the configured S3 bucket for model upload during training and model download during prediction.
- Docker is optional if you want to use the supplied container file.

Install dependencies from the repository root:

```bash
python -m venv .venv
```

Activate the environment, then install:

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

`requirements.txt` installs the project in editable mode via `-e .`.
It also pins the core numerical, dataframe, scikit-learn, imbalanced-learn, and YAML packages imported directly by the project.

## Configuration

Set secrets in your environment for local runs, or provide a local, untracked `.env` file to Docker with `--env-file`. The Python app does not load `.env` automatically. **Never commit real credentials.** The MongoDB upload notebook reads the connection string from `MONGO_DB_URL`. The application’s MongoDB helper also expects this variable.

```powershell
# PowerShell; replace the placeholder locally
$env:MONGO_DB_URL = "<your MongoDB connection string>"
```

```bash
# macOS/Linux; replace the placeholder locally
export MONGO_DB_URL="<your MongoDB connection string>"
```

The `/train` endpoint also requires a private bearer token. Set it before starting the server:

```powershell
$env:TRAINING_TOKEN = "<a long random token>"
```

```bash
export TRAINING_TOKEN="<a long random token>"
```

For AWS, configure credentials using your normal AWS credentials provider (for example, an AWS profile or environment variables) and ensure the identity can read and write the model object in the bucket configured by `AWS_S3_BUCKET_NAME` in `src/constant/__init__.py`. The current code uses bucket name `sensorpw` and object key `model.pkl`.

The Dockerfile does not copy `.env` into the image. Supply environment variables directly or pass a local, untracked `.env` with Docker's `--env-file` option when starting the container.

## Run the web application

From the project root, after installing dependencies and configuring the required environment:

```bash
python app.py
```

The Flask development server listens on port `8080`:

- `GET /` returns a small JSON home response.
- `GET /predict` displays the CSV upload form.
- `POST /predict` processes the uploaded CSV and returns the predicted file.
- `POST /train` starts the training pipeline only when `TRAINING_TOKEN` is configured and the request includes `Authorization: Bearer <TRAINING_TOKEN>`.

The default local host is `127.0.0.1`; debug mode is off by default. Configure `HOST`, `PORT`, or `FLASK_DEBUG` only when needed. The Docker image sets `HOST=0.0.0.0` so the container port can be published.

## Train a model

Training is started by an authenticated `POST /train` request. Set `TRAINING_TOKEN` in the app environment, then send it as a bearer token:

```bash
curl -X POST http://localhost:8080/train \
  -H "Authorization: Bearer $TRAINING_TOKEN"
```

The endpoint returns `503` if no token is configured and `401` if the supplied token is incorrect. The pipeline reads collections from the MongoDB database named `phising` by default (override with `MONGO_DATABASE_NAME`), exports them to a timestamped artifacts directory, validates data, trains and tunes a classifier, and uploads the model to S3.

The data upload notebook is `upload_data_to_db/mongodbupload.ipynb`. It expects the CSV in `upload_data_to_db/` and obtains its MongoDB connection string from `MONGO_DB_URL`.

Training requires:

- a reachable MongoDB instance and valid read access to the expected database/collections;
- data files compatible with `config/training_schema.json` and the filename validation rule;
- AWS credentials with write access to the configured S3 bucket.

## Make predictions

1. Start the Flask app with `python app.py`.
2. Open `http://localhost:8080/predict`.
3. Select a CSV with the 30 feature columns and no `Result` column.
4. Submit the form and save the returned `predicted_file.csv`.

Prediction requires AWS credentials with read access to `<AWS_S3_BUCKET_NAME>/model.pkl`. The default bucket is `sensorpw`; override it with `AWS_S3_BUCKET_NAME`. The checked-in root-level `model.pkl` is not used by the current prediction route: it downloads the model from S3 for each request. If S3 is unavailable or the object is missing, prediction will fail.

## Run with Docker

The Dockerfile uses Python 3.8. Build the image, then provide secrets to the container at runtime. For example, create a local `.env` file with `MONGO_DB_URL`, `TRAINING_TOKEN`, and any needed AWS environment variables; keep it untracked:

```bash
docker build -f DockerFile -t phishguard .
docker run --rm -p 8080:8080 --env-file .env phishguard
```

The container listens on port `8080`. The `.dockerignore` excludes `.env`, so it is not sent in the build context.

## Implementation notes and limitations

- The validation code checks the timestamped CSV filename, exact column names and order, and whether a full column is empty. Declared value types are not checked during training validation.
- The prediction route checks required columns, rejects unexpected or duplicate columns, converts features to numeric values, and limits upload size. It does not authenticate prediction requests.
- The training route now requires a bearer token and only accepts POST requests. Keep `TRAINING_TOKEN` private and use TLS if the app is accessed over a network.
- Exact duplicate rows are removed before splitting, model selection uses cross-validation only on the training partition, and oversampling happens only for final training. The held-out test partition is used once for final accuracy.
- Accuracy alone is not a complete evaluation of phishing detection quality. For deployment, also review precision, recall, F1, calibration, and false-negative rates.
- The included Flask server is a development server. Use a production WSGI server for deployment.
- The GitHub Actions workflow currently contains placeholder lint and test steps; it does not run a real automated test suite.
- The Dockerfile and some dependency pins are legacy and may need updates for current platforms.

## Security

- Keep MongoDB and AWS credentials out of source files, notebooks, logs, Docker images, and commits. Use environment variables, profiles, or a secrets manager.
- Rotate any credential that has previously been committed or shared.
- Do not run the development server with debug mode enabled on a public interface.
- Restrict MongoDB and S3 permissions to the minimum access needed by the pipeline.
