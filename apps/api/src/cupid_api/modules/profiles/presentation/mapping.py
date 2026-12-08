"""Domain -> wire mapping."""

from dataclasses import asdict

from cupid_api.modules.profiles.application.service import ProfileSnapshot
from cupid_api.modules.profiles.domain import catalog as cat
from cupid_api.modules.profiles.domain import models as dm
from cupid_api.modules.profiles.presentation import schemas as s


def to_completeness(c: dm.Completeness) -> s.ProfileCompleteness:
    return s.ProfileCompleteness(
        cupid_ready=c.cupid_ready,
        seeking_ready=c.seeking_ready,
        missing_required=list(c.missing_required),
        missing_recommended=list(c.missing_recommended),
        percent=c.percent,
    )


def to_photo_meta(p: dm.Photo) -> s.PhotoMeta:
    return s.PhotoMeta(
        id=p.id,
        position=p.position,
        width=p.width,
        height=p.height,
        mime_type=p.mime_type,
        byte_size=p.byte_size,
        processing_status=p.processing_status,
        moderation_status=p.moderation_status,
        url=p.url,
    )


def to_my_profile(snapshot: ProfileSnapshot) -> s.MyProfile:
    p = snapshot.profile
    prefs = p.preferences
    if p.updated_at is None:
        msg = "Profile was never saved."
        raise ValueError(msg)
    return s.MyProfile(
        id=p.id,
        roles=s.Roles(cupid=p.roles.cupid, seeking=p.roles.seeking),
        basics=s.Basics(
            first_name=p.basics.first_name,
            birth_date=p.basics.birth_date,
            city=p.basics.city,
            gender=p.basics.gender,
        ),
        about=s.About(
            bio=p.about.bio,
            occupation=p.about.occupation,
            interests=list(p.about.interests),
            lifestyle=list(p.about.lifestyle),
            traits=list(p.about.traits),
        ),
        intent=p.intent,
        prompts=[s.PromptAnswer(question_id=x.question_id, answer=x.answer) for x in p.prompts],
        photos=[to_photo_meta(x) for x in sorted(p.photos, key=lambda ph: ph.position)],
        preferences=(
            s.SearchPreferences(
                genders=list(prefs.genders),
                age_min=prefs.age_min,
                age_max=prefs.age_max,
                max_distance_km=prefs.max_distance_km,
                intents=list(prefs.intents),
                strict=s.StrictPreferences(
                    age=prefs.strict.age,
                    distance=prefs.strict.distance,
                    intent=prefs.strict.intent,
                ),
            )
            if prefs is not None
            else None
        ),
        declared_age=snapshot.declared_age,
        age_verified=False,
        completeness=to_completeness(snapshot.completeness),
        updated_at=p.updated_at,
        version=p.version,
    )


def to_public_view(v: dm.PublicProfile) -> s.PublicProfileView:
    return s.PublicProfileView(
        id=v.id,
        first_name=v.first_name,
        age=v.age,
        city=v.city,
        occupation=v.occupation,
        bio=v.bio,
        interests=list(v.interests),
        lifestyle=list(v.lifestyle),
        traits=list(v.traits),
        intent=v.intent,
        prompts=[s.PromptAnswer(question_id=x.question_id, answer=x.answer) for x in v.prompts],
        photos=[
            s.PublicPhoto(id=x.id, position=x.position, width=x.width, height=x.height, url=x.url)
            for x in v.photos
        ],
    )


def build_catalog() -> s.ProfileCatalog:
    return s.ProfileCatalog(
        interest_categories=[
            s.InterestCategory(
                id=c.id,
                label=c.label,
                interests=[
                    s.InterestOption(id=i, label=cat.INTEREST_LABELS[i]) for i in c.interests
                ],
            )
            for c in cat.INTEREST_CATEGORIES
        ],
        lifestyle_categories=[
            s.LifestyleCategory(
                id=c.id,
                label=c.label,
                exclusive=c.exclusive,
                options=[s.LifestyleOption(id=o, label=cat.LIFESTYLE_LABELS[o]) for o in c.options],
            )
            for c in cat.LIFESTYLE_CATEGORIES
        ],
        traits=[s.TraitOption(id=t, label=label) for t, label in cat.TRAIT_LABELS.items()],
        intents=[
            s.IntentOption(id=i, label=label, description=description)
            for i, (label, description) in cat.INTENT_LABELS.items()
        ],
        genders=[s.GenderOption(id=g, label=label) for g, label in cat.GENDER_LABELS.items()],
        prompts=[s.PromptOption(id=p, label=label) for p, label in cat.PROMPT_LABELS.items()],
        limits=s.ProfileLimits.model_validate(asdict(cat.PROFILE_LIMITS)),
    )
