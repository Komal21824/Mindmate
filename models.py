from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import pytz
import json

db = SQLAlchemy()

# ✅ Set IST timezone
ist = pytz.timezone('Asia/Kolkata')

# ==================== USER MODELS ====================

# ---------------- USER ----------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True)
    user_type = db.Column(db.String(20), default="patient")  # patient, therapist
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))

# ==================== MOOD & JOURNAL MODELS ====================

# ---------------- MOOD ----------------
class Mood(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    mood = db.Column(db.String(50))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(ist)
    )

# ---------------- JOURNAL ----------------
class Journal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(ist)
    )
    tags = db.Column(db.String(500), default="")
    sentiment = db.Column(db.String(50), default="neutral")
    sentiment_score = db.Column(db.Float, default=0.0)

# ==================== THERAPIST MODELS ====================

# ---------------- THERAPIST PROFILE ----------------
class Therapist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True)
    license_number = db.Column(db.String(100), unique=True)
    specialization = db.Column(db.String(200))  # e.g., "Anxiety, Depression, OCD"
    clinic_name = db.Column(db.String(200))
    bio = db.Column(db.Text)
    verified = db.Column(db.Boolean, default=False)  # Admin approval
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))

# ---------------- PATIENT-THERAPIST RELATIONSHIP ----------------
class PatientTherapistRelationship(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    therapist_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default="active")  # active, inactive, ended
    started_date = db.Column(db.DateTime, default=lambda: datetime.now(ist))
    ended_date = db.Column(db.DateTime)
    treatment_goals = db.Column(db.Text)  # Goals agreed upon
    notes_visible = db.Column(db.Boolean, default=True)  # Can therapist see notes
    mood_visible = db.Column(db.Boolean, default=True)  # Can therapist see mood
    journal_visible = db.Column(db.Boolean, default=True)  # Can therapist see journal
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))

# ---------------- THERAPIST NOTES ----------------
class TherapistNotes(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    therapist_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    content = db.Column(db.Text)
    session_date = db.Column(db.DateTime)
    session_type = db.Column(db.String(50))  # in-person, online, follow-up
    mood_observation = db.Column(db.String(100))  # Therapist's observation
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))

# ==================== TREATMENT PLAN MODELS ====================

# ---------------- TREATMENT PLAN ----------------
class TreatmentPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    therapist_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    goals = db.Column(db.Text)  # JSON array of treatment goals
    duration_weeks = db.Column(db.Integer)  # Expected duration
    progress_notes = db.Column(db.Text)
    status = db.Column(db.String(20), default="active")  # active, completed, paused
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(ist), onupdate=lambda: datetime.now(ist))

# ==================== EXERCISE & RECOMMENDATION MODELS ====================

# ---------------- EXERCISE (Assigned by therapist) ----------------
class Exercise(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200))  # "Progressive Muscle Relaxation", "Thought Record", etc
    description = db.Column(db.Text)
    category = db.Column(db.String(50))  # cbt, dbt, mindfulness, behavioral
    difficulty = db.Column(db.String(20))  # beginner, intermediate, advanced
    duration_minutes = db.Column(db.Integer)
    instructions = db.Column(db.Text)  # Step-by-step guide
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))

# ---------------- ASSIGNED EXERCISE ----------------
class AssignedExercise(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    therapist_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    exercise_id = db.Column(db.Integer, db.ForeignKey('exercise.id'))
    assigned_date = db.Column(db.DateTime, default=lambda: datetime.now(ist))
    due_date = db.Column(db.DateTime)
    status = db.Column(db.String(20), default="pending")  # pending, completed, skipped
    completion_notes = db.Column(db.Text)
    completed_date = db.Column(db.DateTime)
    effectiveness_rating = db.Column(db.Integer)  # 1-5 scale
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))
    exercise = db.relationship('Exercise', foreign_keys=[exercise_id])

# ==================== RECOMMENDATION MODELS ====================

# ---------------- RECOMMENDATION ----------------
class Recommendation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    recommendation_type = db.Column(db.String(50))  # activity, content, exercise, meditation
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    recommendation_reason = db.Column(db.Text)  # Why it's recommended
    source = db.Column(db.String(50))  # ml_engine, therapist, system
    tags = db.Column(db.String(200))  # mood, stress, anxiety, etc
    priority = db.Column(db.Integer, default=5)  # 1-10, higher = more important
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))
    expires_at = db.Column(db.DateTime)  # Recommendations can expire

# ---------------- RECOMMENDATION INTERACTION ----------------
class RecommendationInteraction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    recommendation_id = db.Column(db.Integer, db.ForeignKey('recommendation.id'))
    action = db.Column(db.String(20))  # viewed, clicked, completed, dismissed, helpful
    helpful_rating = db.Column(db.Integer)  # 1-5 scale
    feedback = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))
# ---------------- SAVED QUOTES (Affirmation Wall) ----------------
class SavedQuote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    text = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(100), default="Unknown")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(ist))
