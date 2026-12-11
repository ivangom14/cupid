"""Domain -> wire mapping."""

from dataclasses import asdict

from cupid_api.modules.profiles.application.service import DraftView
from cupid_api.modules.profiles.domain import catalog as cat
from cupid_api.modules.profiles.domain import models as m
from cupid_api.modules.profiles.domain.rules import RawAbout, RawBasics, RawPreferences
from cupid_api.modules.profiles.presentation import schemas as s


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
        genders=[s.GenderOption(id=g, label=label) for g, label in cat.GENDER_LABELS.items()],
        prompts=[s.PromptOption(id=p, label=label) for p, label in cat.PROMPT_LABELS.items()],
        limits=s.ProfileLimits.model_validate(asdict(cat.PROFILE_LIMITS)),
    )


def locality_option(locality: m.Locality) -> s.LocalityOption:
    return s.LocalityOption(id=locality.id, name=locality.name, province=locality.province)


def _crop(crop: m.PhotoCrop | None) -> s.PhotoCrop | None:
    return s.PhotoCrop(x=crop.x, y=crop.y, width=crop.width, height=crop.height) if crop else None


def to_my_profile(view: m.OwnerView) -> s.MyProfile:
    profile = view.profile
    prefs = profile.preferences
    completeness = view.completeness
    eligibility = view.eligibility
    return s.MyProfile(
        profile_status=view.status,
        roles=s.Roles(cupid=profile.roles.cupid, seeking=profile.roles.seeking),
        basics=s.Basics(
            first_name=profile.basics.first_name,
            birth_date=profile.basics.birth_date,
            city=locality_option(profile.basics.city) if profile.basics.city else None,
            gender=profile.basics.gender,
        ),
        about=s.About(
            bio=profile.about.bio,
            occupation=profile.about.occupation,
            interests=list(profile.about.interests),
            lifestyle=list(profile.about.lifestyle),
            traits=list(profile.about.traits),
        ),
        prompts=[
            s.PromptAnswer(question_id=p.question_id, answer=p.answer) for p in profile.prompts
        ],
        preferences=(
            s.StoredSearchPreferences(
                genders=list(prefs.genders),
                age_min=prefs.age_min,
                age_max=prefs.age_max,
                max_distance_km=prefs.max_distance_km,
                any_gender=prefs.any_gender,
                version=prefs.version,
            )
            if prefs is not None
            else None
        ),
        declared_age=view.declared_age,
        age_verified=view.age_verified,
        completeness=s.ProfileCompleteness(
            cupid_ready=completeness.cupid_ready,
            seeking_ready=completeness.seeking_ready,
            missing_required=list(completeness.missing_required),
            missing_recommended=list(completeness.missing_recommended),
            percent=completeness.percent,
        ),
        eligibility=s.Eligibility(
            seeking_requested=eligibility.seeking_requested,
            profile_complete=eligibility.profile_complete,
            consent_granted=eligibility.consent_granted,
            account_active=eligibility.account_active,
            age_confirmed=eligibility.age_confirmed,
            eligible=eligibility.eligible,
            visible=eligibility.visible,
            blockers=list(eligibility.blockers),
        ),
        photo_count=view.photo_count,
        updated_at=profile.updated_at,
        version=profile.version,
    )


def to_public_profile_view(profile: m.PublicProfile) -> s.PublicProfileView:
    return s.PublicProfileView(
        first_name=profile.first_name,
        age=profile.age,
        city=profile.city,
        occupation=profile.occupation,
        bio=profile.bio,
        interests=list(profile.interests),
        lifestyle=list(profile.lifestyle),
        traits=list(profile.traits),
        prompts=[
            s.PromptAnswer(question_id=p.question_id, answer=p.answer) for p in profile.prompts
        ],
        photos=[
            s.PublicPhoto(
                id=ph.id,
                position=ph.position,
                width=ph.width,
                height=ph.height,
                url=ph.url,
                crop=_crop(ph.crop),
            )
            for ph in profile.photos
        ],
    )


def to_raw_basics(body: s.BasicsInput) -> RawBasics:
    return RawBasics(first_name=body.first_name, city_id=body.city_id, gender=body.gender)


def to_raw_about(body: s.AboutInput) -> RawAbout:
    return RawAbout(
        bio=body.bio,
        occupation=body.occupation,
        interests=list(body.interests),
        lifestyle=list(body.lifestyle),
        traits=list(body.traits),
    )


def to_raw_preferences(body: s.SearchPreferencesInput) -> RawPreferences:
    return RawPreferences(
        genders=list(body.genders),
        age_min=body.age_min,
        age_max=body.age_max,
        max_distance_km=body.max_distance_km,
        any_gender=body.any_gender,
    )


def to_draft(draft: DraftView) -> s.OnboardingDraft:
    return s.OnboardingDraft(
        step=draft.step,
        values=draft.values,
        revision=draft.revision,
        updated_at=draft.updated_at,
    )
