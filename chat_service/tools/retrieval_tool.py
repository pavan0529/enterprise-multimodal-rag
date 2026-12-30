"""Translate a structured plan into targeted retrieval-tool calls."""


def search_queries(plan, original):
    question = plan.query.strip() or original
    if plan.route == "mixed":
        return [("visual", plan.visual_query.strip() or question),
                ("excel", plan.excel_query.strip() or question)]
    if plan.route == "visual":
        return [("visual", plan.visual_query.strip() or question)]
    if plan.route == "excel":
        return [("excel", plan.excel_query.strip() or question)]
    return [("all", question)]


def retrieve_sources(search, kind, question):
    hits = search.search(question, None if kind == "all" else kind)
    # Protect route boundaries even if the backend unexpectedly returns other types.
    return [hit for hit in hits
            if kind == "all" or hit.get("metadata", {}).get("source_type") == kind]
