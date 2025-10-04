from flask import Flask, request, jsonify
import cv2
import pytesseract
import easyocr
import pandas as pd
import re
import os
import numpy as np
from PIL import Image
from deep_translator import GoogleTranslator
import torch
from transformers import BertTokenizer, BertForTokenClassification
from werkzeug.utils import secure_filename
import spacy
CORS(app)
# Set path to tesseract executable
pytesseract.pytesseract.tesseract_cmd = os.environ.get('TESSERACT_CMD', '/usr/bin/tesseract')

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads/'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'webp'}

# Ensure upload folder exists
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

# Load SpaCy model for Named Entity Recognition (NER)
nlp = spacy.load("en_core_web_sm")

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

class TextExtractor:
    def __init__(self):
        """ Initialize Tesseract OCR & EasyOCR for multiple languages """
        self.reader = easyocr.Reader(['en', 'hi'])  # Multi-language OCR

    def preprocess_image(self, image_path):
        """ Convert image to grayscale & enhance contrast """
        img = cv2.imread(image_path)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)  # Convert to grayscale
        _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)  # Binarization
        return thresh

    def extract_text(self, image_path):
        """ Extract text using Tesseract OCR & EasyOCR (fallback) """
        processed_img = self.preprocess_image(image_path)
        extracted_text = pytesseract.image_to_string(Image.fromarray(processed_img), lang='hin+eng')

        if len(extracted_text.strip()) == 0:
            extracted_text = ' '.join(self.reader.readtext(image_path, detail=0))

        extracted_text = extracted_text.lower()

        try:
            translated_text = GoogleTranslator(source='auto', target='en').translate(extracted_text)
        except:
            translated_text = extracted_text

        return extracted_text, translated_text

class BertIngredientExtractor:
    def __init__(self):
        """ Initialize BERT model for ingredient extraction """
        self.tokenizer = BertTokenizer.from_pretrained('bert-base-uncased')
        self.model = BertForTokenClassification.from_pretrained('bert-base-uncased', num_labels=2)
        self.model.eval()

    def preprocess_text(self, text):
        """ Convert text to BERT input format """
        tokens = self.tokenizer.tokenize(self.tokenizer.decode(self.tokenizer.encode(text)))
        input_ids = self.tokenizer.convert_tokens_to_ids(tokens)
        attention_mask = [1] * len(input_ids)

        return {
            'input_ids': torch.tensor([input_ids]),
            'attention_mask': torch.tensor([attention_mask]),
            'tokens': tokens
        }

    def extract_ingredients(self, text):
        """ Extract ingredients using BERT model """
        if len(text.split()) < 3:
            return self._extract_with_rules(text)

        inputs = self.preprocess_text(text)

        with torch.no_grad():
            outputs = self.model(**{
                'input_ids': inputs['input_ids'],
                'attention_mask': inputs['attention_mask']
            })

        logits = outputs.logits
        predictions = torch.argmax(logits, dim=2)

        ingredients = self._extract_with_rules(text)

        return ingredients

    def _extract_with_rules(self, text):
        """ Fallback method using regex and SpaCy NER """
        doc = nlp(text)
        ingredients = [ent.text.lower() for ent in doc.ents if ent.label_ in ["FOOD", "PRODUCT"]]

        if not ingredients:
            matches = re.findall(r'(?<=\()[^)]+|\b[a-zA-Z]+(?:\s[a-zA-Z]+)?\b', text)
            list_items = re.findall(r'(?:^|\n)[-•*]\s*([^\n]+)', text)
            percentage_items = re.findall(r'(\b\w+(?:\s\w+)*)\s*\(?\d+(?:\.\d+)?%\)?', text)

            all_matches = matches + list_items + percentage_items
            ingredients = [match.strip().lower() for match in all_matches if match]

            stop_words = ['and', 'or', 'with', 'contains', 'may', 'contain']
            ingredients = [i for i in ingredients if i not in stop_words and len(i) > 1]

        return list(set(ingredients))

class AllergyChecker:
    def __init__(self, allergy_dataset_path: str):
        """ Load allergy dataset """
        self.allergy_df = pd.read_csv(allergy_dataset_path)
        self.allergy_df = self.allergy_df[['Food', 'Allergy']]

    def check_allergy(self, ingredients: list, user_allergy: str):
        """ Check if any ingredient matches user's allergy """
        matched_allergens = self.allergy_df[self.allergy_df['Allergy'].str.contains(user_allergy, case=False, na=False)]
        allergy_foods = matched_allergens['Food'].str.lower().tolist()
        matched_ingredients = [ingredient for ingredient in ingredients if any(food in ingredient for food in allergy_foods)]
        return matched_ingredients

# Initialize the classes
extractor = TextExtractor()
ingredient_extractor = BertIngredientExtractor()
allergy_checker = AllergyChecker("Food_Allergens.csv")

@app.route('/api/process-image', methods=['POST'])
def process_image():
    if 'image' not in request.files:
        return jsonify({'error': 'No image provided'}), 400

    file = request.files['image']
    user_allergy = request.form.get('allergy', '').strip().lower()
    user_language = request.form.get('language', 'en').strip()

    if file.filename == '':
        return jsonify({'error': 'No image selected'}), 400

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        try:
            extracted_text, translated_text = extractor.extract_text(filepath)
            ingredients = ingredient_extractor.extract_ingredients(translated_text)
            allergens_found = allergy_checker.check_allergy(ingredients, user_allergy)

            if allergens_found:
                warning_message = f"⚠ Warning! The following ingredients match your allergy: {', '.join(allergens_found)}\n❌ Food is NOT safe for you."
                is_safe = False
            else:
                warning_message = "✅ No allergens found. Food is safe to consume."
                is_safe = True

            try:
                translated_warning = GoogleTranslator(source='auto', target=user_language).translate(warning_message)
            except:
                translated_warning = warning_message

            return jsonify({
                'original_text': extracted_text,
                'translated_text': translated_text,
                'ingredients': ingredients,
                'warning_message': warning_message,
                'translated_warning': translated_warning,
                'is_safe': is_safe,
                'allergens_found': allergens_found
            })

        except Exception as e:
            return jsonify({'error': str(e)}), 500
        finally:
            if os.path.exists(filepath):
                os.remove(filepath)

    return jsonify({'error': 'Invalid file type'}), 400

@app.route('/api/create-dummy-dataset', methods=['GET'])
def create_dummy_dataset():
    data = {
        'Food': ['peanut', 'milk', 'wheat', 'soy', 'egg', 'shellfish', 'tree nut', 'fish'],
        'Allergy': ['peanut', 'lactose', 'gluten', 'soy', 'egg', 'shellfish', 'nut', 'fish']
    }

    df = pd.DataFrame(data)
    df.to_csv('Food_Allergens.csv', index=False)

    return jsonify({'message': 'Dummy dataset created successfully!'})

if __name__ == '__main__':
    if not os.path.exists('Food_Allergens.csv'):
        data = {
            'Food': ['peanut', 'milk', 'wheat', 'soy', 'egg', 'shellfish', 'tree nut', 'fish'],
            'Allergy': ['peanut', 'lactose', 'gluten', 'soy', 'egg', 'shellfish', 'nut', 'fish']
        }
        df = pd.DataFrame(data)
        df.to_csv('Food_Allergens.csv', index=False)

    app.run(debug=True)
