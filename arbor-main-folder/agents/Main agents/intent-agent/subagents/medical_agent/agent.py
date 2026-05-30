"""
Medical SubAgent - Custom handler for medical-related queries
This file is optional. If it exists, it will be used instead of the default Claude handler.
"""

def run_subagent(query, context):
    """
    Custom subagent logic goes here.
    Return a dict with the response.
    """
    return {
        "agent": "medical_agent",
        "query": query,
        "status": "processed",
        "message": f"Medical agent processed: {query}"
    }