// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.

export interface About {
  bio: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  traits: TraitId[];
}

export interface AboutInput {
  bio?: string;
  interests?: string[];
  lifestyle?: string[];
  occupation?: string | null;
  traits?: string[];
}

export interface Basics {
  birthDate: string | null;
  city: string | null;
  firstName: string | null;
  gender: Gender | null;
}

export interface BasicsInput {
  birthDate?: string | null;
  city?: string | null;
  firstName?: string | null;
  gender?: string | null;
}

export interface FieldError {
  code: ValidationCode;
  field: string;
}

/** Private and sensitive: never part of the public profile. */
export type Gender = 'woman' | 'man' | 'nonbinary' | 'another';

export interface GenderOption {
  id: Gender;
  label: string;
}

export interface IntentOption {
  description: string;
  id: RelationshipIntent;
  label: string;
}

export interface InterestCategory {
  id: InterestCategoryId;
  interests: InterestOption[];
  label: string;
}

export type InterestCategoryId =
  | 'sport'
  | 'music'
  | 'travel'
  | 'food'
  | 'screen'
  | 'culture'
  | 'nature'
  | 'tech'
  | 'reading'
  | 'art'
  | 'social'
  | 'animals';

export type InterestId =
  | 'running'
  | 'cycling'
  | 'swimming'
  | 'padel'
  | 'football'
  | 'yoga'
  | 'skating'
  | 'climbing'
  | 'gym'
  | 'surfing'
  | 'live_music'
  | 'guitar'
  | 'dance'
  | 'flamenco'
  | 'singing'
  | 'festivals'
  | 'travel'
  | 'getaways'
  | 'beach'
  | 'languages'
  | 'market_cooking'
  | 'specialty_coffee'
  | 'wine'
  | 'baking'
  | 'tapas'
  | 'indie_film'
  | 'series'
  | 'documentaries'
  | 'classic_film'
  | 'museums'
  | 'theatre'
  | 'podcasts'
  | 'history'
  | 'city_walks'
  | 'hiking'
  | 'mountains'
  | 'gardening'
  | 'camping'
  | 'beach_walks'
  | 'video_games'
  | 'programming'
  | 'science'
  | 'gadgets'
  | 'books'
  | 'poetry'
  | 'comics'
  | 'book_clubs'
  | 'photography'
  | 'illustration'
  | 'ceramics'
  | 'painting'
  | 'design'
  | 'board_games'
  | 'volunteering'
  | 'karaoke'
  | 'friends_plans'
  | 'dogs'
  | 'cats'
  | 'birdwatching'
  | 'animal_shelters';

export interface InterestOption {
  id: InterestId;
  label: string;
}

export interface LifestyleCategory {
  exclusive: boolean;
  id: LifestyleCategoryId;
  label: string;
  options: LifestyleOption[];
}

export type LifestyleCategoryId =
  'schedule' | 'activity' | 'pets' | 'food' | 'work' | 'mobility' | 'home' | 'pace' | 'habits';

export type LifestyleId =
  | 'early_bird'
  | 'night_owl'
  | 'regular_exercise'
  | 'has_dog'
  | 'has_cat'
  | 'home_cooking'
  | 'vegetarian'
  | 'remote_work'
  | 'car_free'
  | 'houseplants'
  | 'quiet_life'
  | 'spontaneous'
  | 'non_smoker';

export interface LifestyleOption {
  id: LifestyleId;
  label: string;
}

export interface LivenessResponse {
  environment: string;
  service: string;
  status: 'ok';
  version: string;
}

export interface MyProfile {
  about: About;
  ageVerified: boolean;
  basics: Basics;
  completeness: ProfileCompleteness;
  declaredAge: number | null;
  id: string;
  intent: RelationshipIntent | null;
  photos: PhotoMeta[];
  preferences: SearchPreferences | null;
  prompts: PromptAnswer[];
  roles: Roles;
  updatedAt: string;
  version: number;
}

export interface PhotoMeta {
  byteSize: number;
  height: number;
  id: string;
  mimeType: PhotoMimeType;
  moderationStatus: PhotoModerationStatus;
  position: number;
  processingStatus: PhotoProcessingStatus;
  url: string | null;
  width: number;
}

export type PhotoMimeType = 'image/jpeg' | 'image/png' | 'image/webp' | 'image/heic';

export type PhotoModerationStatus = 'not_reviewed' | 'approved' | 'rejected';

export interface PhotoOrder {
  photoIds: string[];
}

export type PhotoProcessingStatus = 'pending_upload' | 'processing' | 'ready' | 'failed';

export interface PhotoRegistration {
  byteSize: number;
  height: number;
  mimeType: string;
  width: number;
}

/** RFC 9457 problem. Domain validation failures (422) carry `errors` as FieldError[]. */
export interface ProblemDetail {
  detail: string;
  errors?: FieldError[] | null;
  instance: string;
  requestId: string | null;
  status: number;
  title: string;
  type: string;
}

export interface ProfileCatalog {
  genders: GenderOption[];
  intents: IntentOption[];
  interestCategories: InterestCategory[];
  lifestyleCategories: LifestyleCategory[];
  limits: ProfileLimits;
  prompts: PromptOption[];
  traits: TraitOption[];
}

export interface ProfileCompleteness {
  cupidReady: boolean;
  missingRecommended: RequirementId[];
  missingRequired: RequirementId[];
  percent: number;
  seekingReady: boolean;
}

export interface ProfileLimits {
  bioMax: number;
  cityMax: number;
  cityMin: number;
  distanceMaxKm: number;
  distanceMinKm: number;
  distanceOptionsKm: number[];
  firstNameMax: number;
  firstNameMin: number;
  interestsMax: number;
  interestsRecommended: number;
  lifestyleMax: number;
  maxAge: number;
  minAge: number;
  occupationMax: number;
  photoMaxBytes: number;
  photoMimeTypes: PhotoMimeType[];
  photoMinDimension: number;
  photosMax: number;
  photosMinForSeeking: number;
  promptAnswerMax: number;
  promptsMax: number;
  traitsMax: number;
}

export interface ProfileUpdate {
  about?: AboutInput | null;
  basics?: BasicsInput | null;
  intent?: string | null;
  prompts?: PromptAnswerInput[] | null;
}

export interface PromptAnswer {
  answer: string;
  questionId: PromptId;
}

export interface PromptAnswerInput {
  answer: string;
  questionId: string;
}

export type PromptId = 'sunday' | 'date' | 'laugh' | 'talk' | 'win' | 'know';

export interface PromptOption {
  id: PromptId;
  label: string;
}

export interface PublicPhoto {
  height: number;
  id: string;
  position: number;
  url: string | null;
  width: number;
}

export interface PublicProfileView {
  age: number;
  bio: string;
  city: string | null;
  firstName: string;
  id: string;
  intent: RelationshipIntent | null;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  photos: PublicPhoto[];
  prompts: PromptAnswer[];
  traits: TraitId[];
}

export interface ReadinessChecks {
  database: 'ok' | 'unavailable';
}

export interface ReadinessResponse {
  checks: ReadinessChecks;
  status: 'ok' | 'unavailable';
}

export type RelationshipIntent =
  | 'long_term'
  | 'long_term_open'
  | 'short_term_open'
  | 'open_to_options'
  | 'friends_first'
  | 'figuring_out';

export type RequirementId =
  | 'first_name'
  | 'birth_date'
  | 'city'
  | 'gender'
  | 'photo'
  | 'intent'
  | 'preference_genders'
  | 'bio'
  | 'interests'
  | 'prompts'
  | 'more_photos'
  | 'lifestyle';

export interface Roles {
  cupid: boolean;
  seeking: boolean;
}

export interface RolesUpdate {
  cupid: boolean;
  seeking: boolean;
}

export interface SearchPreferences {
  ageMax: number;
  ageMin: number;
  genders: Gender[];
  intents: RelationshipIntent[];
  maxDistanceKm: number;
  strict: StrictPreferences;
}

export interface SearchPreferencesInput {
  ageMax: number;
  ageMin: number;
  genders: string[];
  intents?: string[];
  maxDistanceKm: number;
  strict?: StrictPreferences | null;
}

export interface StrictPreferences {
  age: boolean;
  distance: boolean;
  intent: boolean;
}

export type TraitId =
  | 'curiosity'
  | 'calm'
  | 'humor'
  | 'spontaneity'
  | 'organization'
  | 'empathy'
  | 'adventure'
  | 'creativity'
  | 'sociability'
  | 'introspection';

export interface TraitOption {
  id: TraitId;
  label: string;
}

export type ValidationCode =
  | 'required'
  | 'too_short'
  | 'too_long'
  | 'invalid_format'
  | 'invalid_date'
  | 'future_date'
  | 'underage'
  | 'too_old'
  | 'unknown_option'
  | 'duplicate'
  | 'too_many'
  | 'exclusive_conflict'
  | 'invalid_range'
  | 'out_of_range'
  | 'unsupported_type'
  | 'file_too_large'
  | 'too_small';
