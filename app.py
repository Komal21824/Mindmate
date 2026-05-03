from flask import Flask, render_template, request, redirect, jsonify, url_for, send_file
from models import (
    db, User, Mood, Journal, Recommendation, RecommendationInteraction,
    Therapist, PatientTherapistRelationship, SavedQuote
)
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from therapist_routes import therapist_bp
from recommendation_engine import RecommendationEngine
import csv
import io
from textblob import TextBlob
from datetime import datetime, timedelta
import pytz
import os
from dotenv import load_dotenv
from google import genai

# ---------------- TIMEZONE (IST) ----------------
ist = pytz.timezone('Asia/Kolkata')

# ---------------- APP CONFIG ----------------
load_dotenv()
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "secret123")

# Database configuration
db_url = os.environ.get("DATABASE_URL", "sqlite:///database.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# ---------------- GEMINI CONFIG ----------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
if GEMINI_API_KEY:
    gemini_client = genai.Client(api_key=GEMINI_API_KEY)
else:
    gemini_client = None
    print("WARNING: GEMINI_API_KEY missing in .env")

# ============ REGISTER THERAPIST BLUEPRINT ============
app.register_blueprint(therapist_bp)

# ---------------- LOGIN MANAGER ----------------
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "/"

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ---------------- CREATE DB ----------------
with app.app_context():
    db.create_all()

# ---------------- AUTH ----------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        user_type = request.form.get("user_type", "patient").strip()

        user = User.query.filter_by(username=username, user_type=user_type).first()

        if user and user.password == password:
            login_user(user)
            if user_type == "therapist":
                return redirect(url_for("therapist.dashboard"))
            else:
                return redirect(url_for("dashboard"))
        else:
            return render_template("login.html", error="Invalid credentials. Please check username, password, and role.")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username").strip()
        password = request.form.get("password").strip()

        if not username or not password:
            return "Fill all fields ❌"

        existing = User.query.filter_by(username=username, user_type="patient").first()
        if existing:
            return "User already exists ❌"

        new_user = User(username=username, password=password, user_type="patient")
        db.session.add(new_user)
        db.session.commit()

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

# ---------------- RECOMMENDATIONS PAGE ----------------
@app.route("/recommendations-page")
@login_required
def recommendations_page():
    return render_template("recommendations.html")

# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
@login_required
def dashboard():
    moods = Mood.query.filter_by(user_id=current_user.id).all()
    mood_list = [m.mood for m in moods]

    journals = Journal.query.filter_by(user_id=current_user.id)\
        .order_by(Journal.created_at.desc()).all()

    # Check if patient has therapist
    therapist_connected = False
    therapist_name = ""
    therapist_specialization = ""
    rel = PatientTherapistRelationship.query.filter_by(
        patient_id=current_user.id,
        status="active"
    ).first()
    if rel:
        therapist_connected = True
        therapist = Therapist.query.filter_by(user_id=rel.therapist_id).first()
        if therapist:
            therapist_user = User.query.get(rel.therapist_id)
            therapist_name = therapist_user.username if therapist_user else "Unknown"
            therapist_specialization = therapist.specialization or "General"

    return render_template("dashboard.html", moods=mood_list, journals=journals,
                         therapist_connected=therapist_connected,
                         therapist_name=therapist_name,
                         therapist_specialization=therapist_specialization)

# ---------------- MOOD ----------------
@app.route("/mood", methods=["GET", "POST"])
@login_required
def mood():
    if request.method == "POST":
        mood_value = request.form.get("mood")

        if mood_value:
            new_mood = Mood(
                mood=mood_value,
                user_id=current_user.id,
                created_at=datetime.now(ist)  # ✅ REAL-TIME FIX
            )
            db.session.add(new_mood)
            db.session.commit()

        return redirect(url_for("mood"))

    moods = Mood.query.filter_by(user_id=current_user.id)\
        .order_by(Mood.created_at.desc()).all()

    return render_template("mood.html", moods=moods)


@app.route("/save_mood", methods=["POST"])
@login_required
def save_mood():
    try:
        data = request.get_json()
        mood_value = data.get("mood")

        new_mood = Mood(
            mood=mood_value,
            user_id=current_user.id,
            created_at=datetime.now(ist)  # ✅ FIX
        )
        db.session.add(new_mood)
        db.session.commit()

        return jsonify({"status": "saved"})
    except Exception as e:
        return jsonify({"error": str(e)})

# ---------------- JOURNAL ----------------
@app.route("/journal", methods=["GET", "POST"])
@login_required
def journal():
    if request.method == "POST":
        content = request.form.get("entry")
        tags = request.form.get("tags", "").strip()

        if content:
            sentiment, score = analyze_sentiment(content)

            entry = Journal(
                content=content,
                user_id=current_user.id,
                tags=tags,
                sentiment=sentiment,
                sentiment_score=score,
                created_at=datetime.now(ist)  # ✅ REAL-TIME FIX
            )
            db.session.add(entry)
            db.session.commit()

        return redirect(url_for("journal"))

    entries = Journal.query.filter_by(user_id=current_user.id)\
        .order_by(Journal.created_at.desc()).all()

    return render_template("journal.html", entries=entries)

# ---------------- FACE PAGE ----------------
@app.route("/face")
@login_required
def face():
    return render_template("face.html")

# ---------------- EMOTION DETECTION ----------------
@app.route("/analyze", methods=["POST"])
@login_required
def analyze():
    try:
        import cv2
        import numpy as np
        from deepface import DeepFace

        file = request.files.get("image")

        if not file:
            return jsonify({"emotion": "No image"})

        npimg = np.frombuffer(file.read(), np.uint8)
        img = cv2.imdecode(npimg, cv2.IMREAD_COLOR)

        if img is None:
            return jsonify({"emotion": "No face"})

        result = DeepFace.analyze(
            img,
            actions=['emotion'],
            enforce_detection=False
        )

        emotion = result[0].get('dominant_emotion', "Unknown")

        # Save mood automatically
        try:
            new_mood = Mood(
                mood=emotion,
                user_id=current_user.id,
                created_at=datetime.now(ist)  # ✅ FIX
            )
            db.session.add(new_mood)
            db.session.commit()
        except:
            pass

        return jsonify({"emotion": emotion})

    except Exception as e:
        print("Analyze Error:", e)
        return jsonify({"emotion": "Error"})

# ---------------- MOOD ANALYTICS ----------------
@app.route("/mood-data")
@login_required
def mood_data():
    moods = Mood.query.filter_by(user_id=current_user.id).all()

    mood_count = {
        "Happy": 0,
        "Sad": 0,
        "Angry": 0,
        "Relaxed": 0
    }

    for m in moods:
        if m.mood in mood_count:
            mood_count[m.mood] += 1

    return jsonify(mood_count)

# ---------------- CHAT ----------------
@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    msg = data.get("message", "")

    if not msg:
        return jsonify({"reply": "I'm listening. Please go ahead."})

    if not gemini_client or os.environ.get("GEMINI_API_KEY") == "your_api_key_here":
        return jsonify({"reply": "Sorry, my brain (Gemini API) is not connected yet! Please add a valid API key to the .env file."})

    try:
        prompt = f"You are MindBot, a compassionate and empathetic AI mental wellness companion. The user says: '{msg}'. Respond to them with empathy and support in a concise manner (max 2-3 sentences)."
        response = gemini_client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        reply = response.text
    except Exception as e:
        print("Gemini API Error:", e)
        reply = "I'm sorry, I seem to be having trouble connecting to my thoughts right now. Please try again later."

    return jsonify({"reply": reply})


@app.route("/chat-ui")
@login_required
def chat_ui():
    return render_template("chat.html")

# ---------------- SENTIMENT ----------------
def analyze_sentiment(text):
    blob = TextBlob(text)
    polarity = blob.sentiment.polarity

    if polarity > 0.1:
        return "positive", polarity
    elif polarity < -0.1:
        return "negative", polarity
    else:
        return "neutral", polarity

# ---------------- EDIT JOURNAL ----------------
@app.route("/edit-journal/<int:entry_id>", methods=["POST"])
@login_required
def edit_journal(entry_id):
    entry = Journal.query.filter_by(id=entry_id, user_id=current_user.id).first()

    if entry:
        content = request.form.get("content")
        tags = request.form.get("tags", "").strip()

        if content:
            entry.content = content
            entry.tags = tags

            sentiment, score = analyze_sentiment(content)
            entry.sentiment = sentiment
            entry.sentiment_score = score

            db.session.commit()

    return redirect(url_for("journal"))

# ---------------- DELETE ----------------
@app.route("/delete-journal/<int:entry_id>", methods=["POST"])
@login_required
def delete_journal(entry_id):
    entry = Journal.query.filter_by(id=entry_id, user_id=current_user.id).first()

    if entry:
        db.session.delete(entry)
        db.session.commit()

    return redirect(url_for("journal"))


@app.route("/delete-mood/<int:mood_id>", methods=["POST"])
@login_required
def delete_mood(mood_id):
    mood = Mood.query.filter_by(id=mood_id, user_id=current_user.id).first()

    if mood:
        db.session.delete(mood)
        db.session.commit()

    return redirect(url_for("mood"))

# ---------------- EXPORT ----------------
@app.route("/export-data")
@login_required
def export_data():
    moods = Mood.query.filter_by(user_id=current_user.id)\
        .order_by(Mood.created_at.desc()).all()

    journals = Journal.query.filter_by(user_id=current_user.id)\
        .order_by(Journal.created_at.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Mood
    writer.writerow(["=== MOOD DATA ==="])
    writer.writerow(["Date", "Mood"])

    for mood in moods:
        date_str = mood.created_at.strftime("%Y-%m-%d %H:%M:%S") if mood.created_at else "N/A"
        writer.writerow([date_str, mood.mood])

    writer.writerow([])

    # Journal
    writer.writerow(["=== JOURNAL ENTRIES ==="])
    writer.writerow(["Date", "Content", "Tags", "Sentiment", "Sentiment Score"])

    for journal in journals:
        date_str = journal.created_at.strftime("%Y-%m-%d %H:%M:%S") if journal.created_at else "N/A"
        writer.writerow([date_str, journal.content, journal.tags, journal.sentiment, journal.sentiment_score])

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"mindmate_{current_user.username}.csv"
    )

# ==================== RECOMMENDATION ENGINE ====================

# ============ GENERATE RECOMMENDATIONS ============
@app.route("/recommendations/generate", methods=["POST"])
@login_required
def generate_recommendations():
    """Generate personalized recommendations for user"""
    try:
        engine = RecommendationEngine(current_user.id)
        recommendations = engine.generate_recommendations()
        
        return jsonify({
            "status": "success",
            "recommendations_generated": len(recommendations),
            "message": "Personalized recommendations generated!"
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ GET ACTIVE RECOMMENDATIONS ============
@app.route("/recommendations", methods=["GET"])
@login_required
def get_recommendations():
    """Get active recommendations for logged-in user"""
    try:
        limit = request.args.get('limit', 5, type=int)
        engine = RecommendationEngine(current_user.id)
        recommendations = engine.get_active_recommendations(limit=limit)
        
        rec_data = []
        for rec in recommendations:
            rec_data.append({
                "id": rec.id,
                "title": rec.title,
                "description": rec.description,
                "type": rec.recommendation_type,
                "reason": rec.recommendation_reason,
                "source": rec.source,
                "priority": rec.priority,
                "created_at": rec.created_at.isoformat()
            })
        
        return jsonify(rec_data), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ RECOMMENDATION FEEDBACK ============
@app.route("/recommendations/<int:rec_id>/feedback", methods=["POST"])
@login_required
def recommendation_feedback(rec_id):
    """Record user feedback on recommendation"""
    try:
        data = request.get_json()
        action = data.get('action')  # viewed, clicked, helpful, dismissed
        rating = data.get('rating')  # 1-5
        
        engine = RecommendationEngine(current_user.id)
        engine.record_interaction(rec_id, action, helpful_rating=rating)
        
        return jsonify({"status": "Feedback recorded"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ WELLNESS INSIGHTS ============
@app.route("/wellness/weekly-report")
@login_required
def weekly_report():
    """Get AI-generated weekly wellness report"""
    try:
        engine = RecommendationEngine(current_user.id)
        report = engine.generate_weekly_report()
        
        if not report:
            return jsonify({"error": "Insufficient data for report"}), 404
        
        return jsonify(report), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ MOOD PATTERNS ============
@app.route("/wellness/mood-patterns")
@login_required
def mood_patterns():
    """Get mood pattern analysis"""
    try:
        engine = RecommendationEngine(current_user.id)
        
        # Get patterns
        mood_analysis = engine.get_mood_pattern_analysis()
        stress_patterns = engine.detect_stress_patterns()
        activity_effectiveness = engine.get_activity_effectiveness()
        
        return jsonify({
            "mood_distribution": mood_analysis,
            "stress_patterns": dict(stress_patterns) if stress_patterns else {},
            "effective_activities": dict(activity_effectiveness) if activity_effectiveness else {}
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ JOURNAL INSIGHTS ============
@app.route("/wellness/journal-insights")
@login_required
def journal_insights():
    """Get insights from recent journal entries"""
    try:
        engine = RecommendationEngine(current_user.id)
        insights = engine.analyze_recent_journals()
        
        if not insights:
            return jsonify({"error": "No recent journal entries"}), 404
        
        return jsonify(insights), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ THERAPIST INFO (Patient View) ============
@app.route("/wellness/therapist-info")
@login_required
def therapist_info():
    """Get information about assigned therapist"""
    try:
        rel = PatientTherapistRelationship.query.filter_by(
            patient_id=current_user.id,
            status="active"
        ).first()
        
        if not rel:
            return jsonify({"assigned": False}), 200
        
        therapist_user = User.query.get(rel.therapist_id)
        therapist = Therapist.query.filter_by(user_id=rel.therapist_id).first()
        
        return jsonify({
            "assigned": True,
            "therapist_name": therapist_user.username,
            "specialization": therapist.specialization,
            "clinic": therapist.clinic_name,
            "treatment_goals": rel.treatment_goals,
            "started_date": rel.started_date.isoformat()
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ SCHEDULE AUTOMATIC RECOMMENDATIONS ============
@app.route("/recommendations/schedule", methods=["POST"])
@login_required
def schedule_recommendations():
    """Schedule automatic recommendation generation (daily/weekly)"""
    try:
        # This would integrate with a task scheduler like APScheduler
        # For now, we return a placeholder
        return jsonify({
            "message": "Recommendation scheduling enabled",
            "frequency": "daily",
            "next_generation": (datetime.now(ist) + timedelta(days=1)).isoformat()
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============ AFFIRMATIONS ============
AFFIRMATIONS = [
    {"text": "I am capable of handling whatever this day holds.", "author": "Unknown"},
    {"text": "My growth is a continuous process, and I am proud of my progress.", "author": "Unknown"},
    {"text": "I deserve to feel at peace and happy.", "author": "Unknown"},
    {"text": "I choose to focus on what I can control and let go of the rest.", "author": "Unknown"},
    {"text": "Every small step I take is bringing me closer to my goals.", "author": "Unknown"},
    {"text": "I am worthy of love, respect, and kindness.", "author": "Unknown"},
    {"text": "My feelings are valid, and it's okay to not be okay sometimes.", "author": "Unknown"},
    {"text": "I have the strength to overcome any obstacle in my path.", "author": "Unknown"},
    {"text": "I am enough exactly as I am.", "author": "Unknown"},
    {"text": "Today, I choose to be kind to myself.", "author": "Unknown"}
]

@app.route("/affirmations")
@login_required
def affirmations():
    return render_template("affirmations.html")

@app.route("/api/affirmations/random")
@login_required
def get_random_affirmation():
    import random
    return jsonify(random.choice(AFFIRMATIONS))

@app.route("/api/affirmations/save", methods=["POST"])
@login_required
def save_affirmation():
    data = request.get_json()
    text = data.get("text")
    author = data.get("author", "Unknown")
    
    if not text:
        return jsonify({"error": "No text"}), 400
        
    # Check if already saved
    existing = SavedQuote.query.filter_by(user_id=current_user.id, text=text).first()
    if existing:
        return jsonify({"status": "already_saved"})
        
    new_quote = SavedQuote(user_id=current_user.id, text=text, author=author)
    db.session.add(new_quote)
    db.session.commit()
    return jsonify({"status": "success"})

@app.route("/api/affirmations/saved")
@login_required
def get_saved_affirmations():
    saved = SavedQuote.query.filter_by(user_id=current_user.id).order_by(SavedQuote.created_at.desc()).all()
    return jsonify([{
        "id": s.id,
        "text": s.text,
        "author": s.author,
        "date": s.created_at.strftime("%b %d, %Y")
    } for s in saved])

@app.route("/api/affirmations/delete/<int:quote_id>", methods=["POST"])
@login_required
def delete_saved_quote(quote_id):
    quote = SavedQuote.query.filter_by(id=quote_id, user_id=current_user.id).first()
    if quote:
        db.session.delete(quote)
        db.session.commit()
        return jsonify({"status": "deleted"})
    return jsonify({"error": "Not found"}), 404

# ============ RUN ============
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host='0.0.0.0', port=port, debug=os.environ.get("DEBUG", "False").lower() == "true")











