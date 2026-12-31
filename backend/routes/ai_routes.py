from flask import Blueprint, request, jsonify
from ..db import get_db
from ..security import login_required, get_current_user_id
from ..ai_assistant import answer_financial_question

ai_bp = Blueprint('ai', __name__)


@ai_bp.route('/api/ai/ask', methods=['POST'])
@login_required
def ask_ai():
    uid = get_current_user_id()
    data = request.get_json(silent=True) or {}
    question = (data.get('question') or '').strip()
    if not question:
        return jsonify({'error': 'Please enter a question.'}), 400
    db = get_db()
    result = answer_financial_question(db, uid, question)
    return jsonify(result), 200
