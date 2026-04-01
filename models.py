import torch
from PIL import Image
from transformers import pipeline, AutoImageProcessor, AutoModelForImageClassification
import os

print("Loading AI Models... This might take a minute on the first run.")

# 1. Load Text Model 
text_analyzer = pipeline("text-classification", model="jy46604790/Fake-News-Bert-Detect")

# 2. Load Image Model (UPDATED to Auto classes to support Swin Transformers)
image_model_name = "umm-maybe/AI-image-detector"
image_processor = AutoImageProcessor.from_pretrained(image_model_name)
image_model = AutoModelForImageClassification.from_pretrained(image_model_name)

def analyze_multimodal(text_content=None, image_path=None):
    """
    Analyzes text, an image, or both to determine if they are fake.
    """
    response = {
        "text_result": None,
        "image_result": None,
        "overall_verdict": "Real" 
    }

    is_fake = False

    # --- TEXT ANALYSIS ---
    if text_content and text_content.strip() != "":
        try:
            text_pred = text_analyzer(text_content[:512])[0] 
            
            label = text_pred['label'].upper()
            score = round(text_pred['score'] * 100, 2)
            
            # jy46604790/Fake-News-Bert-Detect uses LABEL_0 for Fake and LABEL_1 for Real
            display_label = "FAKE NEWS" if "0" in label else "REAL NEWS"
            
            response["text_result"] = f"{display_label} ({score}% confidence)"
            if "0" in label:
                is_fake = True
        except Exception as e:
            response["text_result"] = f"Error analyzing text: {str(e)}"

    # --- IMAGE ANALYSIS ---
    if image_path and os.path.exists(image_path):
        try:
            img = Image.open(image_path).convert("RGB")
            img_inputs = image_processor(images=img, return_tensors="pt")
            
            with torch.no_grad():
                img_logits = image_model(**img_inputs).logits
            
            img_prediction = torch.softmax(img_logits, dim=1)
            
            # The model outputs a probability score for Real vs AI
            fake_prob = img_prediction[0][1].item() 
            
            label = "FAKE/AI-GENERATED" if fake_prob > 0.5 else "AUTHENTIC"
            score = round(fake_prob * 100, 2) if fake_prob > 0.5 else round((1 - fake_prob) * 100, 2)
            
            response["image_result"] = f"{label} ({score}% confidence)"
            if fake_prob > 0.5:
                is_fake = True
        except Exception as e:
            response["image_result"] = f"Error analyzing image: {str(e)}"

    # --- FINAL VERDICT ---
    if is_fake:
        response["overall_verdict"] = "SUSPICIOUS / FAKE"
    else:
        response["overall_verdict"] = "LIKELY REAL"

    return response