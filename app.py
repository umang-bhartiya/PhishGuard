import hmac
from flask import Flask, render_template, jsonify, request, send_file
from src.exception import CustomException
from src.logger import logging as lg
import os,sys

from src.pipeline.train_pipeline import TrainingPipeline
from src.pipeline.predict_pipeline import PredictionPipeline

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

@app.route("/")
def home():
    return jsonify("home")


@app.route("/train", methods=["POST"])
def train_route():
    try:
        training_token = os.getenv("TRAINING_TOKEN")
        if not training_token:
            return jsonify({"error": "Training endpoint is disabled; configure TRAINING_TOKEN."}), 503
        provided_token = request.headers.get("Authorization", "")
        if not hmac.compare_digest(provided_token, f"Bearer {training_token}"):
            return jsonify({"error": "Unauthorized."}), 401

        train_pipeline = TrainingPipeline()
        train_pipeline.run_pipeline()

        return "Training Completed."

    except Exception as e:
        raise CustomException(e,sys)

@app.route('/predict', methods=['POST', 'GET'])
def predict():
    
    try:
        if request.method == 'POST':
            prediction_pipeline = PredictionPipeline(request)
            prediction_file_detail = prediction_pipeline.run_pipeline()

            lg.info("prediction completed. Downloading prediction file.")
            return send_file(prediction_file_detail.prediction_file_path,
                            download_name= prediction_file_detail.prediction_file_name,
                            as_attachment= True)
        
        else:
            return render_template('prediction.html')

    except Exception as e:
        raise CustomException(e,sys)
    


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8080")),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )
