from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, current_user, logout_user, login_required
from flask_mail import Mail, Message
from werkzeug.utils import secure_filename
import os
import random
from datetime import datetime, timedelta

# Import the AI model function from models.py
from models import analyze_multimodal

app = Flask(__name__)
app.config['SECRET_KEY'] = 'super_secret_key_change_in_production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///fakenews.db'
app.config['UPLOAD_FOLDER'] = 'static/uploads'

# --- Email Configuration ---
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'your_email@gmail.com' # Replace with your email
app.config['MAIL_PASSWORD'] = 'your_16_char_app_password' # Replace with App Password
app.config['MAIL_DEFAULT_SENDER'] = 'your_email@gmail.com'

# Initialize Extensions
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
mail = Mail(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ==========================================
# DATABASE MODELS
# ==========================================

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(60), nullable=False)
    is_verified = db.Column(db.Boolean, default=False) 
    otp = db.Column(db.String(6), nullable=True)       
    otp_expiry = db.Column(db.DateTime, nullable=True) 
    detections = db.relationship('DetectionHistory', backref='author', lazy=True)

class DetectionHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text_content = db.Column(db.Text, nullable=True)
    image_filename = db.Column(db.String(100), nullable=True)
    text_result = db.Column(db.String(100), nullable=True)
    image_result = db.Column(db.String(100), nullable=True)
    overall_verdict = db.Column(db.String(50), nullable=False)
    date_posted = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

# ==========================================
# HELPER FUNCTIONS
# ==========================================

def generate_otp():
    return str(random.randint(100000, 999999))

def send_otp_email(user_email, otp_code, subject="Your Fake News Detector OTP"):
    msg = Message(subject, recipients=[user_email])
    msg.body = f"Your Verification Code is: {otp_code}\nThis code will expire in 10 minutes."
    try:
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Email sending failed: {e}")
        return False

# ==========================================
# AUTHENTICATION ROUTES
# ==========================================

@app.route("/register", methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if User.query.filter_by(email=email).first() or User.query.filter_by(username=username).first():
            flash('Account already exists with that email or username.', 'danger')
            return redirect(url_for('register'))
            
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        otp_code = generate_otp()
        expiry_time = datetime.utcnow() + timedelta(minutes=10)
        
        user = User(username=username, email=email, password=hashed_pw, otp=otp_code, otp_expiry=expiry_time)
        db.session.add(user)
        db.session.commit()
        
        send_otp_email(user.email, otp_code, "Verify Your Account")
        session['verification_email'] = user.email 
        
        flash('An OTP has been sent to your email. Please verify.', 'info')
        return redirect(url_for('verify_otp'))
        
    return render_template('register.html')

@app.route("/verify_otp", methods=['GET', 'POST'])
def verify_otp():
    email = session.get('verification_email')
    if not email:
        return redirect(url_for('register'))
        
    user = User.query.filter_by(email=email).first()
    
    if request.method == 'POST':
        entered_otp = request.form.get('otp')
        
        if user.otp == entered_otp and user.otp_expiry > datetime.utcnow():
            user.is_verified = True
            user.otp = None 
            db.session.commit()
            session.pop('verification_email', None)
            flash('Account verified successfully! You can now log in.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Invalid or expired OTP.', 'danger')
            
    return render_template('verify_otp.html', email=email)

@app.route("/resend_otp")
def resend_otp():
    email = session.get('verification_email')
    if not email:
        return redirect(url_for('register'))
        
    user = User.query.filter_by(email=email).first()
    new_otp = generate_otp()
    user.otp = new_otp
    user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
    db.session.commit()
    
    send_otp_email(user.email, new_otp, "Your New OTP Code")
    flash('A new OTP has been sent to your email.', 'info')
    return redirect(url_for('verify_otp'))

@app.route("/login", methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        
        if user and bcrypt.check_password_hash(user.password, password):
            if not user.is_verified:
                session['verification_email'] = user.email
                flash('Please verify your email address first.', 'warning')
                return redirect(url_for('verify_otp'))
                
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Login Unsuccessful. Please check email and password', 'danger')
            
    return render_template('login.html')

@app.route("/forgot_password", methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        
        if user:
            otp_code = generate_otp()
            user.otp = otp_code
            user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
            db.session.commit()
            send_otp_email(user.email, otp_code, "Password Reset OTP")
            session['reset_email'] = user.email
            flash('An OTP has been sent to your email to reset your password.', 'info')
            return redirect(url_for('reset_password'))
        else:
            flash('No account found with that email.', 'danger')
            
    return render_template('forgot_password.html')

@app.route("/reset_password", methods=['GET', 'POST'])
def reset_password():
    email = session.get('reset_email')
    if not email:
        return redirect(url_for('forgot_password'))
        
    user = User.query.filter_by(email=email).first()
    
    if request.method == 'POST':
        entered_otp = request.form.get('otp')
        new_password = request.form.get('new_password')
        
        if user.otp == entered_otp and user.otp_expiry > datetime.utcnow():
            hashed_pw = bcrypt.generate_password_hash(new_password).decode('utf-8')
            user.password = hashed_pw
            user.otp = None
            db.session.commit()
            session.pop('reset_email', None)
            flash('Your password has been updated! You are now able to log in.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Invalid or expired OTP.', 'danger')
            
    return render_template('reset_password.html', email=email)

@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for('login'))

# ==========================================
# MAIN APP ROUTES
# ==========================================

@app.route("/")
def home():
    return render_template('index.html')

@app.route("/about")
def about():
    return render_template('about.html')

@app.route("/dashboard", methods=['GET', 'POST'])
@login_required
def dashboard():
    result = None
    if request.method == 'POST':
        text_input = request.form.get('text_content', '')
        image_file = request.files.get('image_file')
        
        image_path = None
        filename = None
        
        if image_file and image_file.filename != '':
            filename = secure_filename(image_file.filename)
            image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            image_file.save(image_path)
            
        # Run AI Analysis
        analysis = analyze_multimodal(text_content=text_input, image_path=image_path)
        result = analysis
        
        # Save to Database
        detection = DetectionHistory(
            text_content=text_input,
            image_filename=filename,
            text_result=analysis['text_result'],
            image_result=analysis['image_result'],
            overall_verdict=analysis['overall_verdict'],
            author=current_user
        )
        db.session.add(detection)
        db.session.commit()
        
    # Fetch user's history
    history = DetectionHistory.query.filter_by(author=current_user).order_by(DetectionHistory.date_posted.desc()).all()
    
    return render_template('dashboard.html', result=result, history=history)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)