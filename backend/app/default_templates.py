"""
Starter project templates - the "you shouldn't have to build a Website
Redesign template from scratch" set. Every agency gets its own copies of
these (templates are agency-scoped, like everything else) the moment the
agency is created - both freshly seeded demo agencies and real self-serve
signups. Editable/deletable afterwards like any other template; these are
just a useful starting point, not locked-in system templates.

Every template's task list forms a real dependency chain, not just a flat
list with due dates: each task's `start` offset is always >= the `due`
offset of everything it depends on, so instantiating one produces a
project where the dependency-gate rule (a task can't be started before
what it depends on is due) is never accidentally violated by the
template's own numbers. Tasks with no `deps` are independent of each other
and can run in parallel - order between them doesn't matter.
"""
from . import models

STARTER_TEMPLATES = [
    {
        "name": "Website Redesign",
        "description": "End-to-end site redesign, from kickoff through launch.",
        "tasks": [
            ("Kickoff call", "client_visible", "high", 0, 1, []),
            ("Discovery & requirements gathering", "internal", "medium", 1, 3, [0]),
            ("Sitemap & content audit", "internal", "medium", 3, 5, [1]),
            ("Wireframes", "client_visible", "medium", 5, 10, [2]),
            ("Visual design concepts", "client_visible", "high", 10, 15, [3]),
            ("Design revisions", "internal", "medium", 15, 18, [4]),
            ("Client feedback round", "client_visible", "medium", 18, 20, [5]),
            ("Frontend development", "internal", "high", 20, 30, [6]),
            ("CMS / content integration", "internal", "medium", 20, 35, [6]),
            ("QA & cross-browser testing", "internal", "high", 35, 38, [7, 8]),
            ("Client review & sign-off", "client_visible", "high", 38, 40, [9]),
            ("Launch", "client_visible", "urgent", 40, 42, [10]),
        ],
    },
    {
        "name": "Logo Design",
        "description": "A focused logo + brand mark engagement.",
        "tasks": [
            ("Brand discovery questionnaire", "client_visible", "high", 0, 1, []),
            ("Competitor & market research", "internal", "medium", 1, 3, [0]),
            ("Initial concept sketches", "internal", "medium", 3, 7, [1]),
            ("Concept presentation", "client_visible", "high", 7, 10, [2]),
            ("Revision round", "internal", "medium", 10, 13, [3]),
            ("Final logo files & brand guide", "client_visible", "high", 13, 16, [4]),
            ("Delivery & handoff", "client_visible", "medium", 16, 18, [5]),
        ],
    },
    {
        "name": "Brand Marketing Campaign",
        "description": "Strategy through launch for a marketing/social campaign.",
        "tasks": [
            ("Brand strategy workshop", "client_visible", "high", 0, 1, []),
            ("Target audience & messaging framework", "internal", "medium", 1, 5, [0]),
            ("Content calendar draft", "client_visible", "medium", 5, 10, [1]),
            ("Social media asset creation", "internal", "medium", 10, 15, [2]),
            ("Ad campaign copywriting", "internal", "medium", 10, 18, [2]),
            ("Campaign review & approval", "client_visible", "high", 18, 20, [3, 4]),
            ("Campaign launch", "client_visible", "urgent", 20, 22, [5]),
            ("Performance report", "client_visible", "medium", 22, 30, [6]),
        ],
    },
    {
        "name": "Mobile App Development",
        "description": "iOS/Android app build from kickoff through app store launch.",
        "tasks": [
            ("Kickoff & requirements", "client_visible", "high", 0, 2, []),
            ("UX wireframes", "internal", "medium", 2, 8, [0]),
            ("UI design mockups", "client_visible", "high", 8, 15, [1]),
            ("Client design approval", "client_visible", "high", 15, 17, [2]),
            ("Backend API development", "internal", "high", 17, 35, [3]),
            ("Frontend app development", "internal", "high", 17, 35, [3]),
            ("Integration & QA testing", "internal", "high", 35, 42, [4, 5]),
            ("Beta testing with client", "client_visible", "medium", 42, 49, [6]),
            ("Bug fixes & polish", "internal", "medium", 49, 53, [7]),
            ("App store submission & launch", "client_visible", "urgent", 53, 56, [8]),
        ],
    },
    {
        "name": "SEO Audit & Optimization",
        "description": "Technical audit through measurable ranking improvements.",
        "tasks": [
            ("Technical SEO audit", "internal", "medium", 0, 5, []),
            ("Keyword research", "internal", "medium", 0, 5, []),
            ("Competitor analysis", "internal", "medium", 0, 5, []),
            ("Findings presentation", "client_visible", "high", 5, 7, [0, 1, 2]),
            ("On-page optimization implementation", "internal", "high", 7, 18, [3]),
            ("Content recommendations", "client_visible", "medium", 7, 14, [3]),
            ("Results report", "client_visible", "medium", 18, 21, [4]),
        ],
    },
    {
        "name": "Social Media Management (Monthly)",
        "description": "One month's content cycle, strategy through reporting.",
        "tasks": [
            ("Content strategy & calendar", "client_visible", "medium", 0, 3, []),
            ("Content creation (posts/graphics)", "internal", "medium", 3, 10, [0]),
            ("Client content approval", "client_visible", "medium", 10, 12, [1]),
            ("Scheduling & posting", "internal", "medium", 12, 13, [2]),
            ("Community management & engagement", "internal", "low", 13, 28, [3]),
            ("Monthly performance report", "client_visible", "medium", 28, 30, [4]),
        ],
    },
    {
        "name": "Email Marketing Campaign",
        "description": "A single campaign, strategy through performance report.",
        "tasks": [
            ("Campaign strategy & goals", "client_visible", "high", 0, 2, []),
            ("List segmentation", "internal", "medium", 2, 4, [0]),
            ("Email copywriting", "internal", "medium", 4, 8, [1]),
            ("Email design / template", "internal", "medium", 4, 8, [1]),
            ("Client review & approval", "client_visible", "high", 8, 10, [2, 3]),
            ("Campaign send", "client_visible", "urgent", 10, 11, [4]),
            ("Performance report (opens/clicks)", "client_visible", "medium", 11, 14, [5]),
        ],
    },
    {
        "name": "E-commerce Store Launch",
        "description": "Platform setup through go-live for an online store.",
        "tasks": [
            ("Kickoff & platform selection", "client_visible", "high", 0, 3, []),
            ("Store architecture & category planning", "internal", "medium", 3, 7, [0]),
            ("Product catalog setup", "internal", "medium", 7, 20, [1]),
            ("Theme / design customization", "client_visible", "medium", 7, 18, [1]),
            ("Client design approval", "client_visible", "high", 20, 22, [2, 3]),
            ("Payment & shipping integration", "internal", "high", 22, 28, [4]),
            ("QA testing (checkout flow)", "internal", "high", 28, 32, [5]),
            ("Client review & sign-off", "client_visible", "high", 32, 34, [6]),
            ("Store launch", "client_visible", "urgent", 34, 36, [7]),
        ],
    },
    {
        "name": "Content Marketing / Blog Strategy",
        "description": "Editorial strategy through published, reported-on content.",
        "tasks": [
            ("Content audit & strategy session", "client_visible", "high", 0, 3, []),
            ("Editorial calendar creation", "client_visible", "medium", 3, 7, [0]),
            ("Keyword & topic research", "internal", "medium", 3, 7, [0]),
            ("Article writing (batch 1)", "internal", "medium", 7, 18, [1, 2]),
            ("Client review & edits", "client_visible", "medium", 18, 21, [3]),
            ("Publishing & SEO formatting", "internal", "medium", 21, 23, [4]),
            ("Performance report", "client_visible", "medium", 23, 30, [5]),
        ],
    },
    {
        "name": "Video Production",
        "description": "Brief through final delivery for a produced video.",
        "tasks": [
            ("Creative brief & concept approval", "client_visible", "high", 0, 3, []),
            ("Scriptwriting", "internal", "medium", 3, 8, [0]),
            ("Storyboard", "internal", "medium", 8, 12, [1]),
            ("Client script/storyboard approval", "client_visible", "high", 12, 14, [2]),
            ("Filming / production", "internal", "high", 14, 20, [3]),
            ("Editing & rough cut", "internal", "medium", 20, 27, [4]),
            ("Client review round", "client_visible", "medium", 27, 29, [5]),
            ("Final delivery", "client_visible", "urgent", 29, 31, [6]),
        ],
    },
]


def seed_default_templates(db, *, agency_id: str, created_by_user_id: str):
    """Creates one copy of every starter template for this agency, including
    its dependency structure. Safe to call more than once accidentally -
    checks by name first so it never creates duplicates for the same
    agency."""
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
            created_by_user_id=created_by_user_id, is_default=True,
        )
        db.add(template)
        db.flush()

        rows = []
        for i, (title, visibility, priority, start_offset, due_offset, _deps) in enumerate(starter["tasks"]):
            row = models.ProjectTemplateTask(
                agency_id=agency_id, template_id=template.id, title=title,
                priority=models.TaskPriority(priority), visibility=models.Visibility(visibility),
                relative_start_days=start_offset, relative_due_days=due_offset, sort_order=i,
            )
            db.add(row)
            rows.append(row)
        db.flush()

        for i, (_title, _vis, _prio, _start, _due, deps) in enumerate(starter["tasks"]):
            for dep_index in deps:
                db.add(models.ProjectTemplateTaskDependency(
                    agency_id=agency_id, template_task_id=rows[i].id,
                    depends_on_template_task_id=rows[dep_index].id,
                ))
