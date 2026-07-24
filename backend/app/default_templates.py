"""
Starter project templates - the "you shouldn't have to build a Website
Redesign template from scratch" set. Every agency gets its own copies of
these (templates are agency-scoped, like everything else) the moment the
agency is created - both freshly seeded demo agencies and real self-serve
signups. Editable/deletable afterwards like any other template; these are
just a useful starting point, not locked-in system templates.
"""
from . import models

STARTER_TEMPLATES = [
    {
        "name": "Website Redesign",
        "description": "End-to-end site redesign, from kickoff through launch.",
        "tasks": [
            {"title": "Kickoff call", "visibility": "client_visible", "priority": "high", "relative_due_days": 1},
            {"title": "Discovery & requirements gathering", "visibility": "internal", "priority": "medium", "relative_due_days": 3},
            {"title": "Sitemap & content audit", "visibility": "internal", "priority": "medium", "relative_due_days": 5},
            {"title": "Wireframes", "visibility": "client_visible", "priority": "medium", "relative_due_days": 10},
            {"title": "Visual design concepts", "visibility": "client_visible", "priority": "high", "relative_due_days": 15},
            {"title": "Design revisions", "visibility": "internal", "priority": "medium", "relative_due_days": 18},
            {"title": "Client feedback round", "visibility": "client_visible", "priority": "medium", "relative_due_days": 20},
            {"title": "Frontend development", "visibility": "internal", "priority": "high", "relative_due_days": 30},
            {"title": "CMS / content integration", "visibility": "internal", "priority": "medium", "relative_due_days": 35},
            {"title": "QA & cross-browser testing", "visibility": "internal", "priority": "high", "relative_due_days": 38},
            {"title": "Client review & sign-off", "visibility": "client_visible", "priority": "high", "relative_due_days": 40},
            {"title": "Launch", "visibility": "client_visible", "priority": "urgent", "relative_due_days": 42},
        ],
    },
    {
        "name": "Logo Design",
        "description": "A focused logo + brand mark engagement.",
        "tasks": [
            {"title": "Brand discovery questionnaire", "visibility": "client_visible", "priority": "high", "relative_due_days": 1},
            {"title": "Competitor & market research", "visibility": "internal", "priority": "medium", "relative_due_days": 3},
            {"title": "Initial concept sketches", "visibility": "internal", "priority": "medium", "relative_due_days": 7},
            {"title": "Concept presentation", "visibility": "client_visible", "priority": "high", "relative_due_days": 10},
            {"title": "Revision round", "visibility": "internal", "priority": "medium", "relative_due_days": 13},
            {"title": "Final logo files & brand guide", "visibility": "client_visible", "priority": "high", "relative_due_days": 16},
            {"title": "Delivery & handoff", "visibility": "client_visible", "priority": "medium", "relative_due_days": 18},
        ],
    },
    {
        "name": "Brand Marketing Campaign",
        "description": "Strategy through launch for a marketing/social campaign.",
        "tasks": [
            {"title": "Brand strategy workshop", "visibility": "client_visible", "priority": "high", "relative_due_days": 1},
            {"title": "Target audience & messaging framework", "visibility": "internal", "priority": "medium", "relative_due_days": 5},
            {"title": "Content calendar draft", "visibility": "client_visible", "priority": "medium", "relative_due_days": 10},
            {"title": "Social media asset creation", "visibility": "internal", "priority": "medium", "relative_due_days": 15},
            {"title": "Ad campaign copywriting", "visibility": "internal", "priority": "medium", "relative_due_days": 18},
            {"title": "Campaign review & approval", "visibility": "client_visible", "priority": "high", "relative_due_days": 20},
            {"title": "Campaign launch", "visibility": "client_visible", "priority": "urgent", "relative_due_days": 22},
            {"title": "Performance report", "visibility": "client_visible", "priority": "medium", "relative_due_days": 30},
        ],
    },
]


def seed_default_templates(db, *, agency_id: str, created_by_user_id: str):
    """Creates one copy of every starter template for this agency. Safe to
    call more than once accidentally - checks by name first so it never
    creates duplicates for the same agency."""
    for starter in STARTER_TEMPLATES:
        exists = (
            db.query(models.ProjectTemplate)
            .filter(models.ProjectTemplate.agency_id == agency_id, models.ProjectTemplate.name == starter["name"])
            .first()
        )
        if exists:
            continue
        template = models.ProjectTemplate(
            agency_id=agency_id, name=starter["name"], description=starter["description"],
            created_by_user_id=created_by_user_id,
        )
        db.add(template)
        db.flush()
        for i, t in enumerate(starter["tasks"]):
            db.add(models.ProjectTemplateTask(
                agency_id=agency_id, template_id=template.id, title=t["title"],
                priority=models.TaskPriority(t["priority"]), visibility=models.Visibility(t["visibility"]),
                relative_due_days=t["relative_due_days"], sort_order=i,
            ))
