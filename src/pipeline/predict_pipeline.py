import os
import sys
import tempfile
import uuid
import pandas as pd
import json
from dataclasses import dataclass
from flask import request
from werkzeug.utils import secure_filename
from src.logger import logging
from src.exception import CustomException
from src.constant import *
from src.utils.main_utils import MainUtils


@dataclass
class PredictionFileDetail:
    prediction_output_dirname: str = "predictions"
    prediction_file_name:str =  "predicted_file.csv"
    prediction_file_path:str = os.path.join(prediction_output_dirname,prediction_file_name)



class PredictionPipeline:
    def __init__(self, request: request):

        self.request = request
        self.utils = MainUtils()
        self.prediction_file_detail = PredictionFileDetail()



    def save_input_files(self) -> str:

        """
            Method Name :   save_input_files
            Description :   This method saves the input file to the prediction artifacts directory. 
            
            Output      :   input dataframe
            On Failure  :   Write an exception log and then raise an exception
            
            Version     :   1.2
            Revisions   :   moved setup to cloud
        """

        try:
            pred_file_input_dir = "prediction_artifacts"
            os.makedirs(pred_file_input_dir, exist_ok=True)

            input_csv_file = self.request.files.get('file')
            if input_csv_file is None or not input_csv_file.filename:
                raise ValueError("Select a CSV file to upload.")
            filename = secure_filename(input_csv_file.filename)
            if not filename.lower().endswith(".csv"):
                raise ValueError("The uploaded file must have a .csv extension.")
            pred_file_path = os.path.join(
                pred_file_input_dir, f"{uuid.uuid4().hex}_{filename}"
            )
            input_csv_file.save(pred_file_path)


            return pred_file_path
        except Exception as e:
            raise CustomException(e,sys)

    def predict(self, features):
            try:
                os.makedirs("prediction_artifacts", exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    suffix=".pkl", prefix="model_", dir="prediction_artifacts", delete=False
                ) as model_file:
                    model_path = model_file.name
                try:
                    self.utils.download_model(
                        bucket_name=AWS_S3_BUCKET_NAME,
                        bucket_file_name="model.pkl",
                        dest_file_name=model_path,
                    )
                    model = self.utils.load_object(file_path=model_path)
                    return model.predict(features)
                finally:
                    if os.path.exists(model_path):
                        os.remove(model_path)

            except Exception as e:
                raise CustomException(e, sys)
        
    def get_predicted_dataframe(self, input_dataframe_path: str):

        """
            Method Name :   get_predicted_dataframe
            Description :   this method returns the dataframw with a new column containing predictions

            
            Output      :   predicted dataframe
            On Failure  :   Write an exception log and then raise an exception
            
            Version     :   1.2
            Revisions   :   moved setup to cloud
        """
   
        try:

            prediction_column_name : str = TARGET_COLUMN
            input_dataframe: pd.DataFrame = pd.read_csv(input_dataframe_path)

            with open(os.path.join("config", "training_schema.json"), encoding="utf-8") as schema_file:
                expected_columns = [
                    column for column in json.load(schema_file)["ColName"]
                    if column != TARGET_COLUMN
                ]
            missing_columns = sorted(set(expected_columns) - set(input_dataframe.columns))
            unexpected_columns = sorted(set(input_dataframe.columns) - set(expected_columns))
            if missing_columns or unexpected_columns:
                raise ValueError(
                    "Input CSV columns do not match the model schema. "
                    f"Missing: {missing_columns}; unexpected: {unexpected_columns}."
                )
            if input_dataframe.empty:
                raise ValueError("The uploaded CSV has no data rows.")
            if not input_dataframe.columns.is_unique:
                raise ValueError("The uploaded CSV contains duplicate column names.")
            input_dataframe = input_dataframe[expected_columns]
            for column in expected_columns:
                input_dataframe[column] = pd.to_numeric(input_dataframe[column], errors="raise")
            
            predictions = self.predict(input_dataframe)
            input_dataframe[prediction_column_name] = [pred for pred in predictions]
            target_column_mapping = {0:'phising', 1:'safe'}

            input_dataframe[prediction_column_name] = input_dataframe[prediction_column_name].map(target_column_mapping)
            
            os.makedirs( self.prediction_file_detail.prediction_output_dirname, exist_ok= True)
            input_dataframe.to_csv(self.prediction_file_detail.prediction_file_path, index= False)
            logging.info("predictions completed. ")



        except Exception as e:
            raise CustomException(e, sys) from e
        

        
    def run_pipeline(self):
        input_csv_path = None
        try:
            input_csv_path = self.save_input_files()
            self.get_predicted_dataframe(input_csv_path)

            return self.prediction_file_detail


        except Exception as e:
            raise CustomException(e,sys)
        finally:
            if input_csv_path and os.path.exists(input_csv_path):
                os.remove(input_csv_path)
