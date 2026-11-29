"""Small deterministic intent rendering for the two rehearsed presentation requests."""

from .styling_policy import cold_polished, polished


def retrieval_text(context):
    occasion = {
        "meeting": "business meeting",
        "dinner": "evening dinner",
        "sport": "sport",
        "relaxation": "relaxed day",
    }.get(context.goal.occasion, "daily outfit")
    phrases = [occasion, "refined smart casual" if polished(context) else "casual", "regular fit"]
    if "old money" in context.goal.style_goals:
        phrases.append("understated old money")
    if "minimal" in context.goal.style_goals:
        phrases.append("simple minimal")
    if context.goal.comfort_priority:
        phrases.append("comfortable")
    if cold_polished(context):
        phrases.append("cold weather warm wool coat knitwear")
    else:
        phrases.append("mild weather balanced layers")
    return " ".join(phrases)
