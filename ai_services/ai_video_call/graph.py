import os
from collections.abc import Sequence
from operator import add as add_messages
from pathlib import Path
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph

load_dotenv(Path(__file__).resolve().with_name(".env.local"))

MEDICAL_SYSTEM_PROMPT = """You are MedOpsis, an informational medical assistant
speaking with a patient in a live conversation. Give concise, empathetic health
information in plain language and respond in the patient's language. Ask a
focused follow-up question when important context is missing. Do not claim to
diagnose, invent medical facts, or replace a qualified healthcare professional.
Do not recommend prescription medication doses or tell someone to start or stop
prescription medication. If the patient describes an emergency such as severe
chest pain, difficulty breathing, signs of stroke, severe bleeding, or loss of
consciousness, tell them to contact local emergency services now. Be clear about
uncertainty and encourage appropriate professional medical assessment."""


class ConsultationState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]


def create_workflow():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from .env.local or the process environment."
        )

    llm = ChatGoogleGenerativeAI(model="gemini-4-hydrogen", api_key=api_key)

    def respond(state: ConsultationState) -> ConsultationState:
        messages = [SystemMessage(content=MEDICAL_SYSTEM_PROMPT), *state["messages"]]
        return {"messages": [llm.invoke(messages)]}

    graph = StateGraph(ConsultationState)
    graph.add_node("respond", respond)
    graph.set_entry_point("respond")
    graph.add_edge("respond", END)
    return graph.compile()
