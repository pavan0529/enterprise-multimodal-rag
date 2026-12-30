"""Bounded LangGraph route -> retrieve -> retry missing sources -> answer workflow."""
import logging
from chat_service.models.state import QueryPlan, RAGState
from chat_service.tools.retrieval_tool import search_queries, retrieve_sources
from chat_service.utils.citations import build_sources, evidence_payload, finalize_answer, INSUFFICIENT

GREETING = "Hello! Ask me a question about the indexed company documents or spreadsheets."
log = logging.getLogger(__name__)
GREETINGS = {"hi", "hello", "hey", "good morning", "good afternoon", "good evening",
             "thanks", "thank you"}


def build_workflow(settings, model, search):
    from langgraph.graph import START, END, StateGraph

    def plan(state: RAGState):
        message = state["message"]
        if message.lower().strip(" .!?") in GREETINGS:
            result = QueryPlan(route="greeting", query=message, visual_query="", excel_query="")
        else:
            result = model.plan(message, state["history"])
        log.info("RAG route: %s", result.route)
        return {"plan": result}

    def route(state: RAGState):
        return "greeting" if state["plan"].route == "greeting" else "retrieve"

    def greeting(_state):
        return {"answer": GREETING, "status": "greeting", "source_nodes": []}

    def retrieve(state: RAGState):
        hits, missing = [], []
        for kind, question in search_queries(state["plan"], state["message"]):
            valid = retrieve_sources(search, kind, question)
            hits.extend(valid)
            if not build_sources(valid, settings):
                # Retry once with the original question when the rewritten search failed.
                if question != state["message"]:
                    missing.append(kind)
        log.info("Retrieved %d nodes; %d missing search paths", len(hits), len(missing))
        return {"hits": hits, "missing": missing}

    def after_retrieve(state: RAGState):
        return "retry" if state["missing"] else "answer"

    def retry(state: RAGState):
        hits = list(state["hits"])
        for kind in state["missing"]:
            hits.extend(retrieve_sources(search, kind, state["message"]))
        return {"hits": hits, "missing": []}

    def answer(state: RAGState):
        sources = build_sources(state["hits"], settings)
        if not sources:
            return {"answer": INSUFFICIENT, "status": "insufficient", "source_nodes": []}
        evidence = evidence_payload(sources, state["message"])
        draft = model.answer(state["message"], state["history"], state["plan"], evidence)
        result, status, citations = finalize_answer(draft, state["plan"], sources)
        return {"answer": result, "status": status, "source_nodes": citations}

    graph = StateGraph(RAGState)
    graph.add_node("plan", plan)
    graph.add_node("greeting", greeting)
    graph.add_node("retrieve", retrieve)
    graph.add_node("retry", retry)
    graph.add_node("answer", answer)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", route, {"greeting": "greeting", "retrieve": "retrieve"})
    graph.add_conditional_edges("retrieve", after_retrieve, {"retry": "retry", "answer": "answer"})
    graph.add_edge("retry", "answer")
    graph.add_edge("greeting", END)
    graph.add_edge("answer", END)
    return graph.compile()
