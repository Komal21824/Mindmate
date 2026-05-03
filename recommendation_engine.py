"""
Personalized Recommendation Engine for MindMate
Generates recommendations based on:
1. User's mood patterns
2. Historical effectiveness
3. Therapist assignments
4. Collaborative filtering
5. Time-series analysis
"""

from models import (
    db, User, Mood, Journal, Recommendation, RecommendationInteraction,
    AssignedExercise, Exercise, TreatmentPlan, PatientTherapistRelationship
)
from datetime import datetime, timedelta
import pytz
from textblob import TextBlob
from collections import Counter
import json

ist = pytz.timezone('Asia/Kolkata')


class RecommendationEngine:
    """AI-powered recommendation engine for personalized wellness"""

    def __init__(self, user_id):
        self.user_id = user_id
        self.user = User.query.get(user_id)
        self.recommendations = []

    # ============ 1. MOOD-BASED RECOMMENDATIONS ============

    def get_mood_pattern_analysis(self):
        """Analyze user's mood patterns over 30 days"""
        thirty_days_ago = datetime.now(ist) - timedelta(days=30)
        moods = Mood.query.filter(
            Mood.user_id == self.user_id,
            Mood.created_at >= thirty_days_ago
        ).all()

        mood_counts = Counter([m.mood for m in moods])
        
        if not moods:
            return None

        return {
            "total_entries": len(moods),
            "mood_distribution": dict(mood_counts),
            "most_common": mood_counts.most_common(1)[0][0],
            "least_common": mood_counts.most_common()[-1][0] if mood_counts else None,
        }

    def recommend_for_current_mood(self, current_mood):
        """Generate activity recommendations based on current mood"""
        activity_recommendations = {
            "Happy": {
                "activities": ["Practice gratitude journaling", "Share your joy with others", "Capture this moment"],
                "content": ["How to maintain happiness", "Positive psychology articles"],
                "exercises": ["Happiness journaling", "Gratitude meditation"]
            },
            "Sad": {
                "activities": ["Journal your feelings", "Take a walk in nature", "Talk to someone", "Watch uplifting content"],
                "content": ["Depression coping strategies", "Hopeful stories"],
                "exercises": ["Behavioral activation", "Mood log", "Values clarification"]
            },
            "Anxious": {
                "activities": ["Practice deep breathing", "Progressive muscle relaxation", "Grounding exercise", "Physical activity"],
                "content": ["Anxiety management techniques", "Mindfulness guides"],
                "exercises": ["Breathing exercises", "Anxiety hierarchy", "Exposure therapy steps"]
            },
            "Stressed": {
                "activities": ["Meditation", "Yoga", "Break time", "Organize your tasks"],
                "content": ["Stress management", "Time management tips"],
                "exercises": ["Progressive muscle relaxation", "Stress relief techniques"]
            },
            "Neutral": {
                "activities": ["Establish routine", "Reflect on the day", "Plan tomorrow"],
                "content": ["Wellness tips", "Daily habits"],
                "exercises": ["Mindfulness practice", "Daily reflection"]
            }
        }

        recommendations = activity_recommendations.get(current_mood, activity_recommendations["Neutral"])
        return recommendations

    # ============ 2. JOURNAL SENTIMENT-BASED RECOMMENDATIONS ============

    def analyze_recent_journals(self):
        """Analyze recent journal entries for sentiment patterns"""
        seven_days_ago = datetime.now(ist) - timedelta(days=7)
        journals = Journal.query.filter(
            Journal.user_id == self.user_id,
            Journal.created_at >= seven_days_ago
        ).all()

        if not journals:
            return None

        sentiment_scores = [j.sentiment_score for j in journals]
        avg_sentiment = sum(sentiment_scores) / len(sentiment_scores)
        
        # Extract topics
        all_text = " ".join([j.content for j in journals])
        blob = TextBlob(all_text)
        keywords = [word for word, pos in blob.tags if pos in ['NN', 'VB']]
        top_topics = Counter(keywords).most_common(5)

        return {
            "average_sentiment": avg_sentiment,
            "trend": "improving" if avg_sentiment > 0.2 else "declining" if avg_sentiment < -0.2 else "stable",
            "top_topics": [t[0] for t in top_topics],
            "entry_count": len(journals)
        }

    # ============ 3. ACTIVITY EFFECTIVENESS TRACKING ============

    def get_activity_effectiveness(self):
        """Find which activities/exercises helped most"""
        exercises = AssignedExercise.query.filter(
            AssignedExercise.patient_id == self.user_id,
            AssignedExercise.status == "completed"
        ).all()

        if not exercises:
            return {}

        effectiveness_data = {}
        for ex in exercises:
            exercise = Exercise.query.get(ex.exercise_id)
            if exercise:
                if exercise.name not in effectiveness_data:
                    effectiveness_data[exercise.name] = []
                if ex.effectiveness_rating:
                    effectiveness_data[exercise.name].append(ex.effectiveness_rating)

        # Calculate average effectiveness
        avg_effectiveness = {}
        for name, ratings in effectiveness_data.items():
            avg_effectiveness[name] = sum(ratings) / len(ratings)

        return sorted(avg_effectiveness.items(), key=lambda x: x[1], reverse=True)

    # ============ 4. TIME-BASED PATTERN DETECTION ============

    def detect_stress_patterns(self):
        """Detect when user typically experiences stress/low mood"""
        thirty_days_ago = datetime.now(ist) - timedelta(days=30)
        moods = Mood.query.filter(
            Mood.user_id == self.user_id,
            Mood.created_at >= thirty_days_ago
        ).all()

        if not moods:
            return None

        # Group by day of week
        day_mood_map = {
            0: {"name": "Monday", "moods": []},
            1: {"name": "Tuesday", "moods": []},
            2: {"name": "Wednesday", "moods": []},
            3: {"name": "Thursday", "moods": []},
            4: {"name": "Friday", "moods": []},
            5: {"name": "Saturday", "moods": []},
            6: {"name": "Sunday", "moods": []}
        }

        for mood in moods:
            day_of_week = mood.created_at.weekday()
            day_mood_map[day_of_week]["moods"].append(mood.mood)

        # Find most stressed days
        stress_days = {}
        for day_num, day_info in day_mood_map.items():
            if day_info["moods"]:
                stress_count = sum(1 for m in day_info["moods"] if m in ["Sad", "Anxious", "Stressed"])
                stress_days[day_info["name"]] = stress_count

        return sorted(stress_days.items(), key=lambda x: x[1], reverse=True)

    # ============ 5. THERAPIST-BASED RECOMMENDATIONS ============

    def get_therapist_recommendations(self):
        """Get recommendations from assigned therapist"""
        relationship = PatientTherapistRelationship.query.filter_by(
            patient_id=self.user_id,
            status="active"
        ).first()

        if not relationship:
            return []

        # Get pending exercises from therapist
        pending_exercises = AssignedExercise.query.filter(
            AssignedExercise.patient_id == self.user_id,
            AssignedExercise.status == "pending",
            AssignedExercise.due_date <= datetime.now(ist)
        ).all()

        recommendations = []
        for ae in pending_exercises:
            exercise = Exercise.query.get(ae.exercise_id)
            if exercise:
                recommendations.append({
                    "type": "exercise",
                    "title": exercise.name,
                    "description": exercise.description,
                    "instructions": exercise.instructions,
                    "source": "therapist",
                    "priority": 9,  # High priority
                    "due_date": ae.due_date.isoformat()
                })

        return recommendations

    # ============ 6. COLLABORATIVE FILTERING ============

    def get_collaborative_recommendations(self):
        """Find recommendations based on similar users"""
        # Get current user's mood distribution
        current_moods = set([m.mood for m in Mood.query.filter_by(user_id=self.user_id).limit(20).all()])

        if not current_moods:
            return []

        # Find similar users (simple: users with same moods)
        similar_users = db.session.query(Mood.user_id).filter(
            Mood.mood.in_(current_moods),
            Mood.user_id != self.user_id
        ).distinct().all()

        similar_user_ids = [u[0] for u in similar_users[:5]]

        if not similar_user_ids:
            return []

        # Get what helped similar users
        helpful_exercises = AssignedExercise.query.filter(
            AssignedExercise.patient_id.in_(similar_user_ids),
            AssignedExercise.status == "completed",
            AssignedExercise.effectiveness_rating >= 4
        ).all()

        recommendations = []
        for ex in helpful_exercises[:3]:
            exercise = Exercise.query.get(ex.exercise_id)
            if exercise:
                recommendations.append({
                    "type": "exercise",
                    "title": exercise.name,
                    "description": f"Helped other users with similar moods",
                    "source": "collaborative",
                    "priority": 6
                })

        return recommendations

    # ============ 7. GENERATE ALL RECOMMENDATIONS ============

    def generate_recommendations(self):
        """Generate comprehensive personalized recommendations"""
        recommendations = []

        # Get current mood
        latest_mood = Mood.query.filter_by(user_id=self.user_id).order_by(Mood.created_at.desc()).first()
        
        if not latest_mood:
            return []

        current_mood = latest_mood.mood

        # 1. Mood-based recommendations
        mood_recs = self.recommend_for_current_mood(current_mood)
        
        # Add activity recommendations
        for activity in mood_recs.get("activities", [])[:2]:
            rec = Recommendation(
                user_id=self.user_id,
                recommendation_type="activity",
                title=activity,
                description=f"Recommended based on your current {current_mood} mood",
                recommendation_reason="Mood-based activity suggestion",
                source="ml_engine",
                priority=7
            )
            db.session.add(rec)
            recommendations.append(rec)

        # 2. Check journal sentiment trends
        journal_analysis = self.analyze_recent_journals()
        if journal_analysis:
            if journal_analysis["trend"] == "declining":
                rec = Recommendation(
                    user_id=self.user_id,
                    recommendation_type="content",
                    title="Mental Health Check-in",
                    description="Your recent mood has been declining. Consider reaching out to support.",
                    recommendation_reason="Detected declining mood trend",
                    source="ml_engine",
                    priority=8
                )
                db.session.add(rec)
                recommendations.append(rec)

        # 3. Therapist recommendations
        therapist_recs = self.get_therapist_recommendations()
        for t_rec in therapist_recs:
            rec = Recommendation(
                user_id=self.user_id,
                recommendation_type=t_rec["type"],
                title=t_rec["title"],
                description=t_rec["description"],
                recommendation_reason="Assigned by your therapist",
                source="therapist",
                priority=t_rec["priority"],
                expires_at=datetime.fromisoformat(t_rec["due_date"]) if "due_date" in t_rec else None
            )
            db.session.add(rec)
            recommendations.append(rec)

        # 4. Time-based pattern recommendations
        stress_patterns = self.detect_stress_patterns()
        if stress_patterns and stress_patterns[0][1] > 0:
            most_stressed_day = stress_patterns[0][0]
            rec = Recommendation(
                user_id=self.user_id,
                recommendation_type="activity",
                title=f"Prepare for {most_stressed_day}s",
                description=f"You typically feel stressed on {most_stressed_day}s. Plan self-care activities.",
                recommendation_reason="Time-pattern based",
                source="ml_engine",
                priority=6
            )
            db.session.add(rec)
            recommendations.append(rec)

        # 5. Collaborative recommendations
        collab_recs = self.get_collaborative_recommendations()
        for c_rec in collab_recs[:1]:
            rec = Recommendation(
                user_id=self.user_id,
                recommendation_type=c_rec["type"],
                title=c_rec["title"],
                description=c_rec["description"],
                recommendation_reason=c_rec.get("description"),
                source="collaborative",
                priority=c_rec["priority"]
            )
            db.session.add(rec)
            recommendations.append(rec)

        db.session.commit()
        return recommendations

    # ============ 8. GET ACTIVE RECOMMENDATIONS ============

    def get_active_recommendations(self, limit=5):
        """Get active recommendations for user"""
        recs = Recommendation.query.filter(
            Recommendation.user_id == self.user_id,
            (Recommendation.expires_at.is_(None)) | (Recommendation.expires_at > datetime.now(ist))
        ).order_by(Recommendation.priority.desc()).limit(limit).all()

        return recs

    # ============ 9. RECORD RECOMMENDATION INTERACTION ============

    def record_interaction(self, recommendation_id, action, helpful_rating=None, feedback=None):
        """Record user interaction with recommendation"""
        interaction = RecommendationInteraction(
            user_id=self.user_id,
            recommendation_id=recommendation_id,
            action=action,
            helpful_rating=helpful_rating,
            feedback=feedback
        )
        db.session.add(interaction)
        db.session.commit()

        return interaction

    # ============ 10. WELLNESS INSIGHTS ============

    def generate_weekly_report(self):
        """Generate AI wellness report for the week"""
        seven_days_ago = datetime.now(ist) - timedelta(days=7)
        
        moods = Mood.query.filter(
            Mood.user_id == self.user_id,
            Mood.created_at >= seven_days_ago
        ).all()

        journals = Journal.query.filter(
            Journal.user_id == self.user_id,
            Journal.created_at >= seven_days_ago
        ).all()

        if not moods:
            return None

        mood_counts = Counter([m.mood for m in moods])
        avg_sentiment = sum([j.sentiment_score for j in journals]) / len(journals) if journals else 0

        insights = {
            "total_mood_entries": len(moods),
            "total_journal_entries": len(journals),
            "mood_distribution": dict(mood_counts),
            "most_common_mood": mood_counts.most_common(1)[0][0] if mood_counts else None,
            "average_sentiment": round(avg_sentiment, 2),
            "sentiment_trend": "positive" if avg_sentiment > 0.1 else "negative" if avg_sentiment < -0.1 else "neutral",
            "recommendations_count": Recommendation.query.filter(
                Recommendation.user_id == self.user_id,
                Recommendation.created_at >= seven_days_ago
            ).count()
        }

        return insights
