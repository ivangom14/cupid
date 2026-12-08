"""Profile vocabulary: stable ids, labels, categories and limits (single source of truth)."""

from dataclasses import dataclass
from enum import StrEnum


class InterestCategoryId(StrEnum):
    SPORT = "sport"
    MUSIC = "music"
    TRAVEL = "travel"
    FOOD = "food"
    SCREEN = "screen"
    CULTURE = "culture"
    NATURE = "nature"
    TECH = "tech"
    READING = "reading"
    ART = "art"
    SOCIAL = "social"
    ANIMALS = "animals"


class InterestId(StrEnum):
    # sport
    RUNNING = "running"
    CYCLING = "cycling"
    SWIMMING = "swimming"
    PADEL = "padel"
    FOOTBALL = "football"
    YOGA = "yoga"
    SKATING = "skating"
    CLIMBING = "climbing"
    GYM = "gym"
    SURFING = "surfing"
    # music
    LIVE_MUSIC = "live_music"
    GUITAR = "guitar"
    DANCE = "dance"
    FLAMENCO = "flamenco"
    SINGING = "singing"
    FESTIVALS = "festivals"
    # travel
    TRAVEL = "travel"
    GETAWAYS = "getaways"
    BEACH = "beach"
    LANGUAGES = "languages"
    # food
    MARKET_COOKING = "market_cooking"
    SPECIALTY_COFFEE = "specialty_coffee"
    WINE = "wine"
    BAKING = "baking"
    TAPAS = "tapas"
    # screen
    INDIE_FILM = "indie_film"
    SERIES = "series"
    DOCUMENTARIES = "documentaries"
    CLASSIC_FILM = "classic_film"
    # culture
    MUSEUMS = "museums"
    THEATRE = "theatre"
    PODCASTS = "podcasts"
    HISTORY = "history"
    CITY_WALKS = "city_walks"
    # nature
    HIKING = "hiking"
    MOUNTAINS = "mountains"
    GARDENING = "gardening"
    CAMPING = "camping"
    BEACH_WALKS = "beach_walks"
    # tech
    VIDEO_GAMES = "video_games"
    PROGRAMMING = "programming"
    SCIENCE = "science"
    GADGETS = "gadgets"
    # reading
    BOOKS = "books"
    POETRY = "poetry"
    COMICS = "comics"
    BOOK_CLUBS = "book_clubs"
    # art
    PHOTOGRAPHY = "photography"
    ILLUSTRATION = "illustration"
    CERAMICS = "ceramics"
    PAINTING = "painting"
    DESIGN = "design"
    # social
    BOARD_GAMES = "board_games"
    VOLUNTEERING = "volunteering"
    KARAOKE = "karaoke"
    FRIENDS_PLANS = "friends_plans"
    # animals
    DOGS = "dogs"
    CATS = "cats"
    BIRDWATCHING = "birdwatching"
    ANIMAL_SHELTERS = "animal_shelters"


class LifestyleCategoryId(StrEnum):
    SCHEDULE = "schedule"
    ACTIVITY = "activity"
    PETS = "pets"
    FOOD = "food"
    WORK = "work"
    MOBILITY = "mobility"
    HOME = "home"
    PACE = "pace"
    HABITS = "habits"


class LifestyleId(StrEnum):
    EARLY_BIRD = "early_bird"
    NIGHT_OWL = "night_owl"
    REGULAR_EXERCISE = "regular_exercise"
    HAS_DOG = "has_dog"
    HAS_CAT = "has_cat"
    HOME_COOKING = "home_cooking"
    VEGETARIAN = "vegetarian"
    REMOTE_WORK = "remote_work"
    CAR_FREE = "car_free"
    HOUSEPLANTS = "houseplants"
    QUIET_LIFE = "quiet_life"
    SPONTANEOUS = "spontaneous"
    NON_SMOKER = "non_smoker"


class TraitId(StrEnum):
    CURIOSITY = "curiosity"
    CALM = "calm"
    HUMOR = "humor"
    SPONTANEITY = "spontaneity"
    ORGANIZATION = "organization"
    EMPATHY = "empathy"
    ADVENTURE = "adventure"
    CREATIVITY = "creativity"
    SOCIABILITY = "sociability"
    INTROSPECTION = "introspection"


class PromptId(StrEnum):
    SUNDAY = "sunday"
    DATE = "date"
    LAUGH = "laugh"
    TALK = "talk"
    WIN = "win"
    KNOW = "know"


class RelationshipIntent(StrEnum):
    LONG_TERM = "long_term"
    LONG_TERM_OPEN = "long_term_open"
    SHORT_TERM_OPEN = "short_term_open"
    OPEN_TO_OPTIONS = "open_to_options"
    FRIENDS_FIRST = "friends_first"
    FIGURING_OUT = "figuring_out"


class Gender(StrEnum):
    """Private and sensitive: never part of the public profile."""

    WOMAN = "woman"
    MAN = "man"
    NONBINARY = "nonbinary"
    ANOTHER = "another"


class ValidationCode(StrEnum):
    REQUIRED = "required"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    INVALID_FORMAT = "invalid_format"
    INVALID_DATE = "invalid_date"
    FUTURE_DATE = "future_date"
    UNDERAGE = "underage"
    TOO_OLD = "too_old"
    UNKNOWN_OPTION = "unknown_option"
    DUPLICATE = "duplicate"
    TOO_MANY = "too_many"
    EXCLUSIVE_CONFLICT = "exclusive_conflict"
    INVALID_RANGE = "invalid_range"
    OUT_OF_RANGE = "out_of_range"
    UNSUPPORTED_TYPE = "unsupported_type"
    FILE_TOO_LARGE = "file_too_large"
    TOO_SMALL = "too_small"


class RequirementId(StrEnum):
    # required
    FIRST_NAME = "first_name"
    BIRTH_DATE = "birth_date"
    CITY = "city"
    GENDER = "gender"
    PHOTO = "photo"
    INTENT = "intent"
    PREFERENCE_GENDERS = "preference_genders"
    # recommended
    BIO = "bio"
    INTERESTS = "interests"
    PROMPTS = "prompts"
    MORE_PHOTOS = "more_photos"
    LIFESTYLE = "lifestyle"


class PhotoProcessingStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class PhotoModerationStatus(StrEnum):
    NOT_REVIEWED = "not_reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"


class PhotoMimeType(StrEnum):
    JPEG = "image/jpeg"
    PNG = "image/png"
    WEBP = "image/webp"
    HEIC = "image/heic"


REQUIRED_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.FIRST_NAME,
    RequirementId.BIRTH_DATE,
    RequirementId.CITY,
    RequirementId.GENDER,
    RequirementId.PHOTO,
    RequirementId.INTENT,
    RequirementId.PREFERENCE_GENDERS,
)
RECOMMENDED_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.BIO,
    RequirementId.INTERESTS,
    RequirementId.PROMPTS,
    RequirementId.MORE_PHOTOS,
    RequirementId.LIFESTYLE,
)
CUPID_REQUIREMENTS: tuple[RequirementId, ...] = (
    RequirementId.FIRST_NAME,
    RequirementId.BIRTH_DATE,
)


@dataclass(frozen=True)
class ProfileLimits:
    first_name_min: int = 1
    first_name_max: int = 30
    min_age: int = 18
    max_age: int = 99
    city_min: int = 2
    city_max: int = 60
    bio_max: int = 300
    occupation_max: int = 50
    interests_max: int = 10
    interests_recommended: int = 3
    lifestyle_max: int = 6
    traits_max: int = 3
    prompts_max: int = 3
    prompt_answer_max: int = 140
    photos_max: int = 6
    photos_min_for_seeking: int = 1
    photo_max_bytes: int = 10_485_760
    photo_min_dimension: int = 320
    distance_min_km: int = 1
    distance_max_km: int = 300
    distance_options_km: tuple[int, ...] = (5, 10, 25, 50, 100, 200, 300)
    photo_mime_types: tuple[PhotoMimeType, ...] = (
        PhotoMimeType.JPEG,
        PhotoMimeType.PNG,
        PhotoMimeType.WEBP,
        PhotoMimeType.HEIC,
    )


PROFILE_LIMITS = ProfileLimits()


@dataclass(frozen=True)
class InterestCategory:
    id: InterestCategoryId
    label: str
    interests: tuple[InterestId, ...]


@dataclass(frozen=True)
class LifestyleCategory:
    id: LifestyleCategoryId
    label: str
    exclusive: bool
    options: tuple[LifestyleId, ...]


I = InterestId  # noqa: E741
INTEREST_CATEGORIES: tuple[InterestCategory, ...] = (
    InterestCategory(
        InterestCategoryId.SPORT,
        "Deporte",
        (
            I.RUNNING,
            I.CYCLING,
            I.SWIMMING,
            I.PADEL,
            I.FOOTBALL,
            I.YOGA,
            I.SKATING,
            I.CLIMBING,
            I.GYM,
            I.SURFING,
        ),
    ),
    InterestCategory(
        InterestCategoryId.MUSIC,
        "Música",
        (I.LIVE_MUSIC, I.GUITAR, I.DANCE, I.FLAMENCO, I.SINGING, I.FESTIVALS),
    ),
    InterestCategory(
        InterestCategoryId.TRAVEL,
        "Viajes",
        (I.TRAVEL, I.GETAWAYS, I.BEACH, I.LANGUAGES),
    ),
    InterestCategory(
        InterestCategoryId.FOOD,
        "Gastronomía",
        (I.MARKET_COOKING, I.SPECIALTY_COFFEE, I.WINE, I.BAKING, I.TAPAS),
    ),
    InterestCategory(
        InterestCategoryId.SCREEN,
        "Cine y series",
        (I.INDIE_FILM, I.SERIES, I.DOCUMENTARIES, I.CLASSIC_FILM),
    ),
    InterestCategory(
        InterestCategoryId.CULTURE,
        "Cultura",
        (I.MUSEUMS, I.THEATRE, I.PODCASTS, I.HISTORY, I.CITY_WALKS),
    ),
    InterestCategory(
        InterestCategoryId.NATURE,
        "Naturaleza",
        (I.HIKING, I.MOUNTAINS, I.GARDENING, I.CAMPING, I.BEACH_WALKS),
    ),
    InterestCategory(
        InterestCategoryId.TECH,
        "Tecnología",
        (I.VIDEO_GAMES, I.PROGRAMMING, I.SCIENCE, I.GADGETS),
    ),
    InterestCategory(
        InterestCategoryId.READING,
        "Lectura",
        (I.BOOKS, I.POETRY, I.COMICS, I.BOOK_CLUBS),
    ),
    InterestCategory(
        InterestCategoryId.ART,
        "Arte",
        (I.PHOTOGRAPHY, I.ILLUSTRATION, I.CERAMICS, I.PAINTING, I.DESIGN),
    ),
    InterestCategory(
        InterestCategoryId.SOCIAL,
        "Vida social",
        (I.BOARD_GAMES, I.VOLUNTEERING, I.KARAOKE, I.FRIENDS_PLANS),
    ),
    InterestCategory(
        InterestCategoryId.ANIMALS,
        "Animales",
        (I.DOGS, I.CATS, I.BIRDWATCHING, I.ANIMAL_SHELTERS),
    ),
)

INTEREST_LABELS: dict[InterestId, str] = {
    I.RUNNING: "Running",
    I.CYCLING: "Ciclismo",
    I.SWIMMING: "Natación",
    I.PADEL: "Pádel",
    I.FOOTBALL: "Fútbol",
    I.YOGA: "Yoga",
    I.SKATING: "Patinaje",
    I.CLIMBING: "Escalada",
    I.GYM: "Gimnasio",
    I.SURFING: "Surf",
    I.LIVE_MUSIC: "Música en directo",
    I.GUITAR: "Guitarra",
    I.DANCE: "Baile",
    I.FLAMENCO: "Flamenco",
    I.SINGING: "Cantar",
    I.FESTIVALS: "Festivales",
    I.TRAVEL: "Viajar",
    I.GETAWAYS: "Escapadas",
    I.BEACH: "Playa",
    I.LANGUAGES: "Idiomas",
    I.MARKET_COOKING: "Cocina de mercado",
    I.SPECIALTY_COFFEE: "Café de especialidad",
    I.WINE: "Vino",
    I.BAKING: "Repostería",
    I.TAPAS: "Tapeo",
    I.INDIE_FILM: "Cine independiente",
    I.SERIES: "Series",
    I.DOCUMENTARIES: "Documentales",
    I.CLASSIC_FILM: "Cine clásico",
    I.MUSEUMS: "Museos",
    I.THEATRE: "Teatro",
    I.PODCASTS: "Podcasts",
    I.HISTORY: "Historia",
    I.CITY_WALKS: "Paseos por la ciudad",
    I.HIKING: "Senderismo",
    I.MOUNTAINS: "Montaña",
    I.GARDENING: "Jardinería",
    I.CAMPING: "Acampada",
    I.BEACH_WALKS: "Paseos por la playa",
    I.VIDEO_GAMES: "Videojuegos",
    I.PROGRAMMING: "Programación",
    I.SCIENCE: "Ciencia",
    I.GADGETS: "Gadgets",
    I.BOOKS: "Libros",
    I.POETRY: "Poesía",
    I.COMICS: "Cómics",
    I.BOOK_CLUBS: "Clubs de lectura",
    I.PHOTOGRAPHY: "Fotografía",
    I.ILLUSTRATION: "Ilustración",
    I.CERAMICS: "Cerámica",
    I.PAINTING: "Pintura",
    I.DESIGN: "Diseño",
    I.BOARD_GAMES: "Juegos de mesa",
    I.VOLUNTEERING: "Voluntariado",
    I.KARAOKE: "Karaoke",
    I.FRIENDS_PLANS: "Planes con amigos",
    I.DOGS: "Perros",
    I.CATS: "Gatos",
    I.BIRDWATCHING: "Observar aves",
    I.ANIMAL_SHELTERS: "Protectoras de animales",
}

L = LifestyleId
LIFESTYLE_CATEGORIES: tuple[LifestyleCategory, ...] = (
    LifestyleCategory(LifestyleCategoryId.SCHEDULE, "Horarios", True, (L.EARLY_BIRD, L.NIGHT_OWL)),
    LifestyleCategory(LifestyleCategoryId.ACTIVITY, "Actividad", False, (L.REGULAR_EXERCISE,)),
    LifestyleCategory(LifestyleCategoryId.PETS, "Mascotas", False, (L.HAS_DOG, L.HAS_CAT)),
    LifestyleCategory(LifestyleCategoryId.FOOD, "Comida", False, (L.HOME_COOKING, L.VEGETARIAN)),
    LifestyleCategory(LifestyleCategoryId.WORK, "Trabajo", False, (L.REMOTE_WORK,)),
    LifestyleCategory(LifestyleCategoryId.MOBILITY, "Movilidad", False, (L.CAR_FREE,)),
    LifestyleCategory(LifestyleCategoryId.HOME, "Hogar", False, (L.HOUSEPLANTS,)),
    LifestyleCategory(LifestyleCategoryId.PACE, "Ritmo", True, (L.QUIET_LIFE, L.SPONTANEOUS)),
    LifestyleCategory(LifestyleCategoryId.HABITS, "Hábitos", False, (L.NON_SMOKER,)),
)

LIFESTYLE_LABELS: dict[LifestyleId, str] = {
    L.EARLY_BIRD: "Madrugar",
    L.NIGHT_OWL: "Trasnochar",
    L.REGULAR_EXERCISE: "Deporte habitual",
    L.HAS_DOG: "Con perro",
    L.HAS_CAT: "Con gato",
    L.HOME_COOKING: "Cocina en casa",
    L.VEGETARIAN: "Cocina vegetariana",
    L.REMOTE_WORK: "Teletrabajo",
    L.CAR_FREE: "Sin coche",
    L.HOUSEPLANTS: "Plantas en casa",
    L.QUIET_LIFE: "Vida tranquila",
    L.SPONTANEOUS: "Planes de última hora",
    L.NON_SMOKER: "No fumo",
}

TRAIT_LABELS: dict[TraitId, str] = {
    TraitId.CURIOSITY: "Curiosidad",
    TraitId.CALM: "Calma",
    TraitId.HUMOR: "Sentido del humor",
    TraitId.SPONTANEITY: "Espontaneidad",
    TraitId.ORGANIZATION: "Organización",
    TraitId.EMPATHY: "Empatía",
    TraitId.ADVENTURE: "Aventura",
    TraitId.CREATIVITY: "Creatividad",
    TraitId.SOCIABILITY: "Sociabilidad",
    TraitId.INTROSPECTION: "Introspección",
}

INTENT_LABELS: dict[RelationshipIntent, tuple[str, str]] = {
    RelationshipIntent.LONG_TERM: (
        "Relación estable",
        "Busco algo serio y con proyección.",
    ),
    RelationshipIntent.LONG_TERM_OPEN: (
        "Estable, sin prisa",
        "Me gustaría algo estable, a mi ritmo.",
    ),
    RelationshipIntent.SHORT_TERM_OPEN: (
        "Algo casual, abierto a más",
        "Sin etiquetas por ahora, pero abierto a que evolucione.",
    ),
    RelationshipIntent.OPEN_TO_OPTIONS: (
        "Ver qué surge",
        "Estoy abierto a distintas posibilidades.",
    ),
    RelationshipIntent.FRIENDS_FIRST: (
        "Primero amistad",
        "Prefiero conocer a la persona antes de pensar en más.",
    ),
    RelationshipIntent.FIGURING_OUT: (
        "Aún lo estoy descubriendo",
        "Todavía no tengo claro lo que busco.",
    ),
}

GENDER_LABELS: dict[Gender, str] = {
    Gender.WOMAN: "Mujer",
    Gender.MAN: "Hombre",
    Gender.NONBINARY: "Persona no binaria",
    Gender.ANOTHER: "Otra identidad",
}

PROMPT_LABELS: dict[PromptId, str] = {
    PromptId.SUNDAY: "Mi domingo perfecto es…",
    PromptId.DATE: "Mi cita ideal sería…",
    PromptId.LAUGH: "Algo que siempre me hace reír…",
    PromptId.TALK: "Podría pasar horas hablando de…",
    PromptId.WIN: "La mejor forma de conquistarme es…",
    PromptId.KNOW: "Una cosa que deberías saber de mí…",
}

# Reverse lookup: lifestyle option -> its category (for exclusivity rules).
LIFESTYLE_CATEGORY_OF: dict[LifestyleId, LifestyleCategory] = {
    option: category for category in LIFESTYLE_CATEGORIES for option in category.options
}
