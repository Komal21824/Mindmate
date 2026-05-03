"""
Therapist Integration Routes for MindMate
Handles therapist registration, patient connections, notes, and treatment plans
"""

from flask import Blueprint, request, jsonify, render_template, redirect, url_for
from flask_login import login_required, current_user
from models import (
    db, User, Therapist, PatientTherapistRelationship, TherapistNotes,
    TreatmentPlan, Exercise, AssignedExercise, Mood, Journal, Recommendation
)
from datetime import datetime, timedelta
import pytz
import secrets
import json

therapist_bp = Blueprint('therapist', __name__, url_prefix='/therapist')
ist = pytz.timezone('Asia/Kolkata')


# ============ THERAPIST REGISTRATION & PROFILE ============

@therapist_bp.route('/register', methods=['GET', 'POST'])
def register_therapist():
    """Register as a therapist"""
    error = None
    success = None

    if request.method == 'POST':
        try:
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '').strip()
            email = request.form.get('email', '').strip()
            license_number = request.form.get('license_number', '').strip()
            specialization = request.form.get('specialization', '').strip()
            clinic_name = request.form.get('clinic_name', '').strip()
            bio = request.form.get('bio', '').strip()

            if not username or not password or not license_number:
                error = "Username, password, and license number are required."
                return render_template('therapist_register.html', error=error)

            # Check if user exists
            if User.query.filter_by(username=username).first():
                error = "Username already exists. Please choose another."
                return render_template('therapist_register.html', error=error)

            # Check if license number already registered
            if Therapist.query.filter_by(license_number=license_number).first():
                error = "A therapist with this license number is already registered."
                return render_template('therapist_register.html', error=error)

            # Create user account
            user = User(
                username=username,
                password=password,  # TODO: Hash password
                email=email if email else None,
                user_type="therapist"
            )
            db.session.add(user)
            db.session.flush()

            # Create therapist profile
            therapist = Therapist(
                user_id=user.id,
                license_number=license_number,
                specialization=specialization,
                clinic_name=clinic_name,
                bio=bio if bio else None,
                verified=True  # Auto-verify for easy testing
            )
            db.session.add(therapist)
            db.session.commit()

            success = "Registration successful! You can now login to your Therapist Dashboard."
            return render_template('therapist_register.html', success=success)

        except Exception as e:
            db.session.rollback()
            error = "Registration failed: " + str(e)
            return render_template('therapist_register.html', error=error)

    return render_template('therapist_register.html')


# ============ PATIENT-THERAPIST LINKING ============

@therapist_bp.route('/link-patient', methods=['POST'])
@login_required
def link_patient():
    """Patient provides code to connect with therapist"""
    try:
        data = request.get_json()
        therapist_code = data.get('therapist_code')

        # Verify therapist code (simple: therapist_id)
        therapist = Therapist.query.get(therapist_code)
        if not therapist or not therapist.verified:
            return jsonify({"error": "Invalid or unverified therapist"}), 400

        # Check if relationship already exists
        existing = PatientTherapistRelationship.query.filter_by(
            patient_id=current_user.id,
            therapist_id=therapist.user_id,
            status="active"
        ).first()

        if existing:
            return jsonify({"error": "Already connected to this therapist"}), 400

        # Create relationship
        relationship = PatientTherapistRelationship(
            patient_id=current_user.id,
            therapist_id=therapist.user_id,
            treatment_goals="Patient to fill in goals"
        )
        db.session.add(relationship)
        db.session.commit()

        return jsonify({
            "message": "Successfully linked with therapist!",
            "relationship_id": relationship.id
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@therapist_bp.route('/request-code', methods=['GET'])
@login_required
def get_therapist_code():
    """Get code to share with patients"""
    therapist = Therapist.query.filter_by(user_id=current_user.id).first()
    
    if not therapist:
        return jsonify({"error": "Not a registered therapist"}), 400

    if not therapist.verified:
        return jsonify({"error": "Therapist account not yet verified"}), 400

    return jsonify({
        "therapist_code": therapist.id,
        "share_link": f"/therapist/link-patient?code={therapist.id}"
    })


# ============ THERAPIST DASHBOARD ============

@therapist_bp.route('/dashboard')
@login_required
def dashboard():
    """Therapist dashboard - view all patients"""
    therapist = Therapist.query.filter_by(user_id=current_user.id).first()
    
    if not therapist:
        return redirect(url_for('therapist.register_therapist'))

    # Get all active patient relationships
    relationships = PatientTherapistRelationship.query.filter_by(
        therapist_id=current_user.id,
        status="active"
    ).all()

    patients_data = []
    all_latest_moods = []
    total_pending = 0

    for rel in relationships:
        patient = User.query.get(rel.patient_id)
        
        # Get latest mood
        latest_mood = Mood.query.filter_by(user_id=rel.patient_id).order_by(
            Mood.created_at.desc()
        ).first()

        if latest_mood:
            all_latest_moods.append(latest_mood.mood)

        # Get recent mood data
        seven_days_ago = datetime.now(ist) - timedelta(days=7)
        recent_moods = Mood.query.filter(
            Mood.user_id == rel.patient_id,
            Mood.created_at >= seven_days_ago
        ).count()

        # Get pending exercises
        pending_exercises = AssignedExercise.query.filter(
            AssignedExercise.patient_id == rel.patient_id,
            AssignedExercise.status == "pending"
        ).count()
        total_pending += pending_exercises

        patients_data.append({
            "patient_id": patient.id,
            "username": patient.username,
            "relationship_id": rel.id,
            "latest_mood": latest_mood.mood if latest_mood else "Unknown",
            "mood_timestamp": latest_mood.created_at if latest_mood else None,
            "recent_mood_entries": recent_moods,
            "pending_exercises": pending_exercises,
            "treatment_goals": rel.treatment_goals,
            "started_date": rel.started_date
        })

    # Compute summary stats
    total_active_treatments = TreatmentPlan.query.filter_by(
        therapist_id=current_user.id, status="active"
    ).count()

    from collections import Counter
    mood_counter = Counter(all_latest_moods)
    average_patient_mood = mood_counter.most_common(1)[0][0] if mood_counter else "N/A"

    return render_template('therapist_dashboard.html',
        patients=patients_data,
        therapist=therapist,
        total_active_treatments=total_active_treatments,
        pending_assignments=total_pending,
        average_patient_mood=average_patient_mood
    )


# ============ PATIENT DETAILS & HISTORY ============

@therapist_bp.route('/patient/<int:patient_id>')
@login_required
def patient_details(patient_id):
    """View detailed patient information"""
    therapist = Therapist.query.filter_by(user_id=current_user.id).first()
    
    if not therapist:
        return jsonify({"error": "Not a therapist"}), 403

    # Verify therapist has access to this patient
    rel = PatientTherapistRelationship.query.filter_by(
        patient_id=patient_id,
        therapist_id=current_user.id,
        status="active"
    ).first()

    if not rel:
        return jsonify({"error": "Access denied"}), 403

    patient = User.query.get(patient_id)
    
    # Get mood history (30 days)
    thirty_days_ago = datetime.now(ist) - timedelta(days=30)
    moods = Mood.query.filter(
        Mood.user_id == patient_id,
        Mood.created_at >= thirty_days_ago
    ).order_by(Mood.created_at.desc()).all()

    # Get journals
    journals = Journal.query.filter_by(user_id=patient_id).order_by(
        Journal.created_at.desc()
    ).limit(10).all()

    # Get therapist notes for this patient
    notes = TherapistNotes.query.filter_by(
        patient_id=patient_id,
        therapist_id=current_user.id
    ).order_by(TherapistNotes.created_at.desc()).all()

    # Get treatment plan
    treatment_plan = TreatmentPlan.query.filter_by(
        patient_id=patient_id,
        therapist_id=current_user.id,
        status="active"
    ).first()

    # Get available exercises
    from models import Exercise, AssignedExercise
    exercises = Exercise.query.all()

    # Get assigned exercises
    assigned_exercises = AssignedExercise.query.filter_by(
        patient_id=patient_id,
        therapist_id=current_user.id
    ).order_by(AssignedExercise.created_at.desc()).all()

    return render_template('patient_details.html',
        patient=patient,
        moods=moods,
        journals=journals,
        notes=notes,
        treatment_plan=treatment_plan,
        relationship=rel,
        exercises=exercises,
        assigned_exercises=assigned_exercises
    )


# ============ THERAPIST NOTES ============

@therapist_bp.route('/add-note/<int:patient_id>', methods=['POST'])
@login_required
def add_note(patient_id):
    """Add observation/notes for patient"""
    try:
        therapist = Therapist.query.filter_by(user_id=current_user.id).first()
        
        if not therapist:
            return jsonify({"error": "Not a therapist"}), 403

        # Verify access
        rel = PatientTherapistRelationship.query.filter_by(
            patient_id=patient_id,
            therapist_id=current_user.id,
            status="active"
        ).first()

        if not rel:
            return jsonify({"error": "Access denied"}), 403

        data = request.get_json()
        session_date_str = data.get('session_date', datetime.now(ist).isoformat())
        if session_date_str.endswith('Z'):
            session_date_str = session_date_str.replace('Z', '+00:00')
            
        note = TherapistNotes(
            patient_id=patient_id,
            therapist_id=current_user.id,
            content=data.get('content'),
            session_date=datetime.fromisoformat(session_date_str),
            session_type=data.get('session_type', 'follow-up'),
            mood_observation=data.get('mood_observation')
        )
        db.session.add(note)
        db.session.commit()

        return jsonify({
            "message": "Note added successfully",
            "note_id": note.id
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ TREATMENT PLAN MANAGEMENT ============

@therapist_bp.route('/treatment-plan/<int:patient_id>', methods=['POST'])
@login_required
def create_treatment_plan(patient_id):
    """Create or update treatment plan"""
    try:
        therapist = Therapist.query.filter_by(user_id=current_user.id).first()
        
        if not therapist:
            return jsonify({"error": "Not a therapist"}), 403

        # Verify access
        rel = PatientTherapistRelationship.query.filter_by(
            patient_id=patient_id,
            therapist_id=current_user.id,
            status="active"
        ).first()

        if not rel:
            return jsonify({"error": "Access denied"}), 403

        data = request.get_json()

        # Update or create
        plan = TreatmentPlan.query.filter_by(
            patient_id=patient_id,
            therapist_id=current_user.id,
            status="active"
        ).first()

        if plan:
            plan.goals = json.dumps(data.get('goals', []))
            plan.duration_weeks = data.get('duration_weeks', 12)
            plan.progress_notes = data.get('progress_notes', '')
            plan.updated_at = datetime.now(ist)
        else:
            plan = TreatmentPlan(
                patient_id=patient_id,
                therapist_id=current_user.id,
                goals=json.dumps(data.get('goals', [])),
                duration_weeks=data.get('duration_weeks', 12),
                progress_notes=data.get('progress_notes', '')
            )
            db.session.add(plan)

        db.session.commit()

        return jsonify({
            "message": "Treatment plan saved",
            "plan_id": plan.id
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ============ EXERCISE ASSIGNMENT ============

@therapist_bp.route('/assign-exercise/<int:patient_id>', methods=['POST'])
@login_required
def assign_exercise(patient_id):
    """Assign therapeutic exercise to patient"""
    try:
        therapist = Therapist.query.filter_by(user_id=current_user.id).first()
        
        if not therapist:
            return jsonify({"error": "Not a therapist"}), 403

        data = request.get_json()
        exercise_id = data.get('exercise_id')
        due_date_str = data.get('due_date')

        if due_date_str and due_date_str.endswith('Z'):
            due_date_str = due_date_str.replace('Z', '+00:00')
            
        assigned = AssignedExercise(
            patient_id=patient_id,
            therapist_id=current_user.id,
            exercise_id=exercise_id,
            due_date=datetime.fromisoformat(due_date_str) if due_date_str else None
        )
        db.session.add(assigned)
        db.session.commit()

        # Also create recommendation
        exercise = Exercise.query.get(exercise_id)
        rec = Recommendation(
            user_id=patient_id,
            recommendation_type="exercise",
            title=f"Assigned: {exercise.name}",
            description=exercise.description,
            recommendation_reason="Assigned by your therapist",
            source="therapist",
            priority=9,
            expires_at=assigned.due_date if assigned.due_date else None
        )
        db.session.add(rec)
        db.session.commit()

        return jsonify({
            "message": "Exercise assigned",
            "assigned_id": assigned.id
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@therapist_bp.route('/exercises')
@login_required
def get_exercises():
    """Get list of available therapeutic exercises"""
    category = request.args.get('category')
    
    query = Exercise.query
    if category:
        query = query.filter_by(category=category)

    exercises = query.all()

    return jsonify([{
        "id": e.id,
        "name": e.name,
        "description": e.description,
        "category": e.category,
        "difficulty": e.difficulty,
        "duration_minutes": e.duration_minutes
    } for e in exercises])


# ============ PATIENT ENDPOINTS (For patients to view therapist content) ============

@therapist_bp.route('/my-therapist')
@login_required
def my_therapist():
    """View assigned therapist and treatment info"""
    rel = PatientTherapistRelationship.query.filter_by(
        patient_id=current_user.id,
        status="active"
    ).first()

    if not rel:
        return render_template('my_therapist.html', therapist=None)

    therapist_user = User.query.get(rel.therapist_id)
    therapist = Therapist.query.filter_by(user_id=rel.therapist_id).first()

    # Get therapist notes
    notes = TherapistNotes.query.filter_by(
        patient_id=current_user.id,
        therapist_id=rel.therapist_id
    ).order_by(TherapistNotes.created_at.desc()).limit(5).all()

    # Get treatment plan
    plan = TreatmentPlan.query.filter_by(
        patient_id=current_user.id,
        therapist_id=rel.therapist_id,
        status="active"
    ).first()

    # Get assigned exercises
    exercises = AssignedExercise.query.filter_by(
        patient_id=current_user.id,
        therapist_id=rel.therapist_id
    ).order_by(AssignedExercise.created_at.desc()).all()

    return render_template('my_therapist.html',
        therapist=therapist,
        therapist_user=therapist_user,
        notes=notes,
        plan=plan,
        exercises=exercises,
        relationship=rel
    )


@therapist_bp.route('/submit-exercise/<int:assigned_id>', methods=['POST'])
@login_required
def submit_exercise(assigned_id):
    """Patient submits completed exercise"""
    try:
        assigned = AssignedExercise.query.get(assigned_id)
        
        if not assigned or assigned.patient_id != current_user.id:
            return jsonify({"error": "Access denied"}), 403

        data = request.get_json()
        assigned.status = "completed"
        assigned.completion_notes = data.get('notes')
        assigned.completed_date = datetime.now(ist)
        assigned.effectiveness_rating = data.get('effectiveness_rating')

        db.session.commit()

        return jsonify({
            "message": "Exercise submission recorded",
            "assigned_id": assigned.id
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@therapist_bp.route('/treatment-summary')
@login_required
def treatment_summary():
    """Get summary of treatment progress"""
    rel = PatientTherapistRelationship.query.filter_by(
        patient_id=current_user.id,
        status="active"
    ).first()

    if not rel:
        return jsonify({"error": "No active treatment"}), 404

    # Get stats
    total_exercises = AssignedExercise.query.filter_by(
        patient_id=current_user.id
    ).count()

    completed_exercises = AssignedExercise.query.filter_by(
        patient_id=current_user.id,
        status="completed"
    ).count()

    # Get effectiveness average
    effectiveness_ratings = [e.effectiveness_rating for e in
        AssignedExercise.query.filter_by(patient_id=current_user.id, status="completed").all()
        if e.effectiveness_rating]

    avg_effectiveness = sum(effectiveness_ratings) / len(effectiveness_ratings) if effectiveness_ratings else 0

    return jsonify({
        "total_exercises": total_exercises,
        "completed_exercises": completed_exercises,
        "completion_rate": f"{(completed_exercises/total_exercises*100):.1f}%" if total_exercises > 0 else "0%",
        "average_effectiveness": round(avg_effectiveness, 2),
        "therapist_name": User.query.get(rel.therapist_id).username,
        "treatment_duration_weeks": (datetime.now(ist) - rel.started_date).days // 7
    })
