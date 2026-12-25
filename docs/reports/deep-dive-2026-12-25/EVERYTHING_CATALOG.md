# AETHERIUS EXHAUSTIVE MECHANISM / MODULE / FEATURE / PLUGIN / SETTINGS CATALOG

Generated from pinned canonical trees and retained local extracted snapshots. Full per-file symbol records are in `symbol_catalog.json.gz`; full paths in `FULL_FILE_INDEX.md`; untruncated per-file symbol view in `COMPLETE_SYMBOL_INDEX.md`.

## Symbol summary

| Repository | Paths | Symbol files | Classes | Functions | Methods | TS/JS exports | Routes | Hooks | Structs | Enums | Macros | SQL tables | PS cmdlets | Rust traits | Env vars |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Aetherius-OS | 11161 | 4709 | 3951 | 4651 | 13189 | 7407 | 517 | 1853 | 17 | 23 | 103 | 782 | 50 | 60 | 186 |
| Aetherius_One | 786 | 310 | 351 | 580 | 1494 | 499 | 2 | 121 | 1 | 0 | 1 | 0 | 0 | 0 | 22 |
| Genesis | 127 | 133 | 231 | 346 | 739 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| Agent-Bridge | 803 | 508 | 1381 | 1194 | 5258 | 6 | 0 | 2 | 0 | 0 | 0 | 0 | 4 | 0 | 15 |
| MAT | 7263 | 112 | 3 | 23 | 37 | 274 | 0 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| CryptoMonopoly | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Genesis-Model | 139 | 64 | 107 | 166 | 342 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| IDE-Workspace | 289 | 119 | 24 | 26 | 94 | 491 | 2 | 121 | 1 | 0 | 1 | 0 | 0 | 0 | 3 |
| Pi-Agent | 568 | 179 | 294 | 514 | 1256 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 17 |
| LedgerLands | 184 | 68 | 0 | 0 | 0 | 330 | 11 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 22 |
| football-card-game | 230 | 84 | 0 | 0 | 0 | 97 | 0 | 94 | 0 | 0 | 0 | 0 | 0 | 0 | 5 |
| Poietek | 1106 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Universal-Bridge | 196 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hive-mind-rea-template | 239 | 23 | 3 | 128 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 19 | 0 | 12 |


## Aetherius-OS

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 8 | 0 | 0 | 0 | 114 | 0 | 0 | 0 | 2 | achievements, mockValidators, aiConsciousnessLayers, aiTradingPlatforms, allUsers, loggedInUser, groups, buildChecklistData, knowledgeBaseData, milestonesData, realityResources, chatSessions, commerceData, courses, enrolledCourses, creatorMarketplaceItems, desktopItems, mainMenuItems, osMenuStructures, settingsConfig … |
| `.opencode/plugins` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `api/mock-api.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | mockEndpoints, MockEndpoint |
| `api/server.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `apps/Athena` | 1 | 0 | 0 | 0 | 29 | 0 | 0 | 0 | 0 | estimateTokens, createAthena, ModelRouter, ToolRegistry, Planner, WorkingMemory, LongTermMemory, AgentCoordinator, TaskStore, EvaluationSuite, ScriptedModel, AthenaRuntime, ModelSpec, Provider, RouteRequest, ToolParameter, ToolDefinition, ToolResult, PlanStep, MemoryTurn … |
| `apps/Decentralized Messaging App` | 1 | 0 | 0 | 0 | 27 | 0 | 0 | 0 | 0 | encrypt, decrypt, generateFederationKeys, createMessaging, InMemoryDeliveryBus, InMemoryEmailOutbox, MessagingService, FederationService, PresenceService, EmailBridge, MemberRole, MessageKind, CallSignalType, Participant, Conversation, ConversationKey, Attachment, CallSignal, EncryptedPayload, Message … |
| `apps/LedgerLands` | 68 | 0 | 0 | 0 | 330 | 11 | 4 | 0 | 22 | defineConfig, playMatch, summarise, teamDiagnostics, PLAYER_IDS, FFA_TEAMS, TEAM_2V2_TEAMS, tierFor, settleHeadToHead, blankRating, leaderboard, DEFAULT_RATING_CONFIG, RankTier, RatingConfig, PlayerRating, MatchOutcome, LedgerError, DoubleEntryLedger, LedgerAccountCode, LedgerEntryType … |
| `apps/accessibility` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | AccessibilityVersion, Accessibility, ContrastMode, MotionMode, AccessibilitySettings, Announcement, AccessibilityOptions |
| `apps/aetherius-access` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | AccessibilityService, AccessibilityProfile, AccessOptions |
| `apps/aetherius-accessible` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Accessible, Profile, AccessibleOptions |
| `apps/aetherius-accounts` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Accounts, Invoice, AccountsOptions |
| `apps/aetherius-analytics` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | Analytics, Dashboard, Report, AnalyticsOptions |
| `apps/aetherius-api-lab` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ApiLab, RequestCollection, ApiLabOptions |
| `apps/aetherius-app-suite` | 47 | 0 | 0 | 0 | 203 | 0 | 0 | 0 | 1 | CanvasApp, StrokeKind, StrokeElement, Layer, CanvasDocumentState, CanvasOptions, adapters, HostAdapter, DurableNotesService, durableNotesService, contentHashOf, PhotoLibrary, Album, Photo, AddPhotoInput, PhotoOptions, DocumentAdapter, fixturesLibrary, documentAdapter, FormatFixture … |
| `apps/aetherius-archive` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ArchiveManager, ArchiveEntry, ArchiveOptions |
| `apps/aetherius-athena-athletics` | 2 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | ATHLETICS_DRILLS, ATHLETICS_SAFETY, THROWS_TRACKING_FIELDS, HURDLES_TRACKING_FIELDS, ADDITIONAL_AUDIO, Discipline, AthleticsDrill, AthleticsCoach, PracticeLog, SessionPlan |
| `apps/aetherius-athena-health` | 2 | 0 | 0 | 0 | 46 | 0 | 0 | 0 | 0 | startOfUtcDay, weekWindow, monthWindow, ExerciseLibrary, PlanBuilder, ActivityLog, GoalTracker, RecoveryTracker, WellbeingJournal, HealthPrivacy, AthenaHealth, HEALTH_DISCLAIMER, DATA_DISCLAIMER, EXERCISE_CATEGORIES, EQUIPMENT, HEALTH_FLAGS, ACTIVITY_KINDS, ExerciseCategory, Equipment, HealthFlag … |
| `apps/aetherius-backup` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | BackupService, Snapshot, BackupOptions |
| `apps/aetherius-bio-lab` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | BioLab, Experiment, BioLabOptions |
| `apps/aetherius-broadcast` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Broadcast, Stream, BroadcastOptions |
| `apps/aetherius-browser` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | validateTabUrl, Browser, Tab, BrowserOptions |
| `apps/aetherius-business` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Business, Order, BusinessOptions |
| `apps/aetherius-calculator` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Calculator, CalculationHistory, CalculatorOptions |
| `apps/aetherius-calendar` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | CalendarService, Event, CalendarOptions |
| `apps/aetherius-camera` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Camera, Photo, CameraOptions |
| `apps/aetherius-campaigns` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Campaigns, Campaign, CampaignsOptions |
| `apps/aetherius-canvas` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | Canvas, ShapeKind, CanvasShape, CanvasBoard, CanvasOptions |
| `apps/aetherius-clipboard` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Clipboard, ClipboardEntry, ClipboardOptions |
| `apps/aetherius-clock` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ClockService, Alarm, ClockOptions |
| `apps/aetherius-cloud` | 14 | 0 | 0 | 0 | 42 | 0 | 0 | 9 | 0 | sync_heads, sync_changes, cloud_provider, cloud_resource, provider_health, cloud_task, cloud_usage, cloud_deployment, cloud_worker, MemorySyncRepository, D1SyncRepository, HeadRecord, ApplyResult, ChangesPage, RepositoryState, SyncRepository, D1Result, D1PreparedStatement, D1Database, handleRequest … |
| `apps/aetherius-commerce` | 2 | 0 | 0 | 0 | 16 | 0 | 0 | 0 | 0 | Commerce, Product, CartItem, CommerceOptions, LocalTestPaymentProvider, CommerceService, CartLine, Cart, OrderLine, OrderStatus, Order, PaymentRequest, PaymentResult, PaymentProvider |
| `apps/aetherius-community` | 1 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | CommunityService, Group, Membership, Post, Comment, CommunityEvent, Report, CommunityOptions |
| `apps/aetherius-companion` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | CompanionService, Notification, CompanionOptions |
| `apps/aetherius-compute` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ComputeService, Container, ComputeOptions |
| `apps/aetherius-compute-notebook` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ComputeNotebook, Cell, NotebookOptions |
| `apps/aetherius-contacts` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ContactsService, Contact, ContactsOptions |
| `apps/aetherius-course-author` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | CourseAuthor, Lesson, CourseAuthorOptions |
| `apps/aetherius-crm` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | CRM, Deal, CRMOptions |
| `apps/aetherius-crossplatform` | 4 | 0 | 0 | 0 | 74 | 0 | 0 | 0 | 0 | runCli, CliServices, CliResult, canonical, RuntimeKernel, CapabilitySandbox, ModuleRegistry, WorkspaceLayout, ExtensionRegistry, ConfigService, Telemetry, Packager, PLATFORM_VERSION, KernelPhase, KernelTask, KernelRunResult, KernelSnapshot, ModuleState, ModuleContext, ModuleDefinition … |
| `apps/aetherius-data-flows` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | DataFlows, DataFlow, DataFlowsOptions |
| `apps/aetherius-database` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | Database, Table, QueryResult, DatabaseOptions |
| `apps/aetherius-design` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Design, DesignProject, DesignOptions |
| `apps/aetherius-desktop` | 2 | 0 | 0 | 0 | 24 | 0 | 0 | 0 | 0 | SettingsService, DefaultAppService, InstallerPlanner, DESKTOP_VERSION, OS_FAMILIES, OS_LABELS, OS_PRESETS, DEFAULT_SETTING_FIELDS, APP_ROLES, DEFAULT_APP_CATALOG, OsFamily, SettingType, SettingScope, SettingValue, SettingField, ResolvedSetting, SettingsExport, SettingsOptions, AppRole, DefaultApp … |
| `apps/aetherius-devices` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | DeviceManager, Device, DevicesOptions |
| `apps/aetherius-diagnostics` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | DiagnosticsService, DiagnosticResult, DiagnosticsOptions |
| `apps/aetherius-diskUtility` | 3 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | DiskUtilityVersion, DiskUtility, VolumeKind, EncryptionState, Volume, RepairJob, Benchmark, DiskUtilityOptions |
| `apps/aetherius-documents` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Documents, Document, DocumentsOptions |
| `apps/aetherius-drive` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | DriveService, VehicleProfile, DriveOptions |
| `apps/aetherius-earth-lab` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | EarthLab, Observation, EarthLabOptions |
| `apps/aetherius-editor` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Editor, EditorBuffer, EditorOptions |
| `apps/aetherius-energy` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Energy, EnergyModel, EnergyOptions |
| `apps/aetherius-engine` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Engine, Scene, EngineOptions |
| `apps/aetherius-engineering` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | EngineeringService, Part, EngineeringOptions |
| `apps/aetherius-engineering-studio` | 12 | 0 | 0 | 0 | 60 | 0 | 8 | 0 | 2 | defineConfig, createDefaultStudio, DesignRegistry, FeatureHistory, Assembly, EngineeringProject, EngineeringStudioService, CategoryId, Dimension, Material, DesignParameter, ParametricModel, DesignRevision, RegistryEntry, Feature, Joint, AssemblyComponent, ProjectMetadata, App, EngineeringDesignStudio … |
| `apps/aetherius-events` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | EventService, Actor, Event, Ticket, Order |
| `apps/aetherius-family` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | FamilyService, FamilyProfile, FamilyOptions |
| `apps/aetherius-files` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | FileSystem, FileEntry, FileSystemOptions |
| `apps/aetherius-finance` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | FinanceService, Account, Transaction, FinanceOptions |
| `apps/aetherius-focus` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | FocusService, FocusSession, FocusOptions |
| `apps/aetherius-food-wiki` | 4 | 0 | 0 | 0 | 60 | 0 | 0 | 0 | 0 | renderToneWav, createAthenaFoodTools, LocationAtlas, RecipeBook, FrequencyLibrary, FoodWikiApp, PHOTO_NOTE, RIFE_DISCLAIMER, LOCATION_KINDS, BUILT_IN_FREQUENCIES, NAVIGATION_SCREENS, DEFAULT_PREFERENCES, LocationKind, GeoPoint, FoodLocation, AddLocationInput, LocationOptions, RecipeIngredient, Recipe, AddRecipeInput … |
| `apps/aetherius-football-card-game` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | FootballCardGame, CardKind, PlayerState, PlayLog |
| `apps/aetherius-forms` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | FormsService, FormField, FormSchema, FormResponse, FormsOptions |
| `apps/aetherius-games` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | GamesService, GameLibraryEntry, GamesOptions |
| `apps/aetherius-guide` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | GuideService, HelpArticle, GuideOptions |
| `apps/aetherius-health` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | HealthService, HealthRecord, HealthOptions |
| `apps/aetherius-health-library` | 2 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | parseFrequencyList, parseFrequencies, digest, createHealthLibrary, HealthLibraryService, HEALTH_DISCLAIMER, LIBRARY_RULES_VERSION, FrequencyRecord, FrequencySource, FrequencyDataset, ParseResult |
| `apps/aetherius-ide` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | IDE, Project, IDEOptions |
| `apps/aetherius-industrial` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Industrial, Device, IndustrialOptions |
| `apps/aetherius-innovation` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Innovation, Patent, InnovationOptions |
| `apps/aetherius-input` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | InputService, InputMethod, InputOptions |
| `apps/aetherius-jobs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | JobService, Actor, Job, Application |
| `apps/aetherius-knowledge` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Knowledge, Page, KnowledgeOptions |
| `apps/aetherius-language` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | LanguageService, Translation, LanguageOptions |
| `apps/aetherius-layout` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Layout, Page, LayoutOptions |
| `apps/aetherius-learning` | 1 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | LearningService, Course, Lesson, Enrollment, QuizQuestion, Quiz, QuizAttempt, Assignment, Submission, LearningOptions |
| `apps/aetherius-ledgerlands` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | PropertyLedger, Actor, LedgerEntry |
| `apps/aetherius-legal` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | LegalService, Actor, Clause, Contract, Matter, Checklist |
| `apps/aetherius-mail` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | MailService, Mailbox, Email, MailOptions |
| `apps/aetherius-maps` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | MapService, RoutePlanner, Point, MapMarker, RouteStep, MapOptions |
| `apps/aetherius-mediaPlayer` | 3 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | MediaPlayerVersion, MediaPlayer, RepeatMode, PlaybackState, Track, Playlist, QueueEntry, MediaPlayerOptions |
| `apps/aetherius-medical-research` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | MedicalResearch, Study, MedicalResearchOptions |
| `apps/aetherius-meet` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | MeetService, Meeting, MeetOptions |
| `apps/aetherius-messages` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | Messaging, Message, Thread, MessagingOptions |
| `apps/aetherius-ml-ops` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | MlOps, Experiment, MlOpsOptions |
| `apps/aetherius-model-lab` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ModelLab, Experiment, ModelLabOptions |
| `apps/aetherius-monitor` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SystemMonitor, ProcessSnapshot, MonitorOptions |
| `apps/aetherius-music` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | MusicLibrary, Track, Playlist, MusicOptions |
| `apps/aetherius-nearby` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | NearbyService, Device, NearbyOptions |
| `apps/aetherius-network` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | NetworkService, NetworkProfile, NetworkOptions |
| `apps/aetherius-news` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | NewsService, NewsItem, NewsOptions |
| `apps/aetherius-node-graph` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | NodeGraph, Node, Edge, NodeGraphOptions |
| `apps/aetherius-notes` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | NotesService, Note, NotesOptions |
| `apps/aetherius-operations` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Operations, Alert, OperationsOptions |
| `apps/aetherius-pdf` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | PdfVersion, PdfDocuments, PdfDocument, PdfAnnotation, PdfFormField, PdfOptions |
| `apps/aetherius-people` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | People, Employee, PeopleOptions |
| `apps/aetherius-photos` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | PhotosService, PhotoAlbum, PhotoEntry, PhotosOptions |
| `apps/aetherius-pipelines` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Pipelines, Pipeline, PipelinesOptions |
| `apps/aetherius-preview` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | PreviewService, DocumentPreview, PreviewOptions |
| `apps/aetherius-print` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | PrintService, PrintJob, PrintOptions |
| `apps/aetherius-property` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | PropertyService, Actor, Property, Application, MaintenanceRequest, ConstructionProject |
| `apps/aetherius-reader` | 3 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | ReaderVersion, EReader, BookFormat, Book, ReadingProgress, Bookmark, Highlight, ReaderOptions |
| `apps/aetherius-recorder` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | Recorder, SessionState, CaptureMode, RecordingSession, Recording, RecorderOptions |
| `apps/aetherius-reminders` | 3 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | RemindersVersion, Reminders, ReminderPriority, LocationTrigger, Subtask, Reminder, ReminderOptions, CreateReminderInput |
| `apps/aetherius-remote` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | RemoteService, Session, RemoteOptions |
| `apps/aetherius-renderer` | 1 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | encodePng, renderScene, renderPng, canvasToScene, Renderer, ShapeKind, SceneShape, Scene, RenderJob, RendererOptions |
| `apps/aetherius-research` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Research, Source, ResearchOptions |
| `apps/aetherius-safety` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SafetyService, EmergencyContact, SafetyOptions |
| `apps/aetherius-scan` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Scan, ScanCapture, ScanOptions |
| `apps/aetherius-scientific-visuals` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | ScientificVisuals, Visual, ScientificVisualsOptions |
| `apps/aetherius-screenshot` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | ScreenshotVersion, Screenshots, CaptureScope, CaptureFormat, Capture, ScreenshotOptions |
| `apps/aetherius-search` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SearchService, SearchIndex, SearchOptions |
| `apps/aetherius-security` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SecurityScanner, ScanResult, SecurityOptions |
| `apps/aetherius-service` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Service, Ticket, ServiceOptions |
| `apps/aetherius-settings` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SettingsService, Setting, SettingsOptions |
| `apps/aetherius-sheets` | 2 | 0 | 0 | 0 | 23 | 0 | 0 | 0 | 0 | Sheets, CellValue, EvalValue, SheetCell, SheetData, Workbook, SheetsOptions, tokenize, parse, evaluate, computeChecksum, MAX_FORMULA_LENGTH, MAX_NESTING_DEPTH, MAX_RANGE_SIZE, MAX_EVAL_STEPS, CellRef, CellAddress, RangeReference, TokenKind, Token … |
| `apps/aetherius-slides` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | Slides, SlideElement, Slide, Deck, SlidesOptions |
| `apps/aetherius-source` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | Source, Repository, Commit, SourceOptions |
| `apps/aetherius-spatial` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | SpatialService, SpatialObject, SpatialOptions |
| `apps/aetherius-store` | 3 | 0 | 0 | 0 | 34 | 0 | 0 | 0 | 0 | AppStore, AppEntry, InstallPlan, StoreOptions, parseSemver, compareSemver, satisfies, canonical, versionDigest, DemoSignatureVerifier, OwnsEverything, AetheriusStore, STORE_VERSION, PLATFORMS, CHANNELS, ARCHES, Platform, Channel, Arch, Semver … |
| `apps/aetherius-sync` | 5 | 0 | 0 | 0 | 39 | 0 | 0 | 0 | 0 | getOrCreateDeviceId, resolveConflict, SyncEngine, SyncEngineOptions, SyncReport, SyncStatus, isSafeId, isSafeKey, canonicalJson, hash64, revisionOf, createChange, validateChange, winsOver, winnerOf, sameValue, SYNC_LIMITS, SyncChange, SyncPushRequest, SyncPushSource … |
| `apps/aetherius-taskManager` | 3 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | TaskManagerVersion, TaskManager, ProcessState, ProcessEntry, TaskManagerOptions |
| `apps/aetherius-tasks` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | TasksService, Task, TasksOptions |
| `apps/aetherius-terminal` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Terminal, CommandResult, TerminalOptions |
| `apps/aetherius-textEditor` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | TextEditorVersion, TextEditor, EditorDocument, TextStats, OutlineEntry, EditorOptions |
| `apps/aetherius-travel` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | TravelService, Actor, TravelKind, TravelItem, TripItem, Trip |
| `apps/aetherius-updates` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | UpdatesService, UpdateManifest, UpdatesOptions |
| `apps/aetherius-vault` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Vault, Credential, VaultOptions |
| `apps/aetherius-video` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | VideoLibrary, VideoPlayer, Video, PlaybackState, VideoOptions |
| `apps/aetherius-virtual-stage` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | VirtualStage, Scene, VirtualStageOptions |
| `apps/aetherius-vpn` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | VpnVersion, Vpn, VpnProtocol, VpnServer, VpnProfile, ConnectionState, VpnOptions |
| `apps/aetherius-wallet` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | Wallet, Pass, WalletOptions |
| `apps/aetherius-wear` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | WearService, WearableDevice, WearOptions |
| `apps/aetherius-weather` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | WeatherService, ForecastDay, WeatherOptions |
| `apps/aetherius-writer` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | Writer, BlockKind, DocBlock, WriterDocument, WriterOptions |
| `apps/app-kit` | 15 | 0 | 0 | 0 | 54 | 0 | 0 | 0 | 0 | JsonFileRepository, newId, slugify, nowIso, WorkflowService, WorkflowDefinition, WorkflowStep, WorkflowInstance, ActorContext, tokenize, SearchIndex, SearchDocument, SearchHit, basePolicies, PermissionEngine, PolicyRule, StorageAdapter, normaliseTags, ContentService, ContentState … |
| `apps/app-launcher` | 3 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | AppLauncherVersion, AppLauncher, LaunchableApp, LauncherOptions |
| `apps/backup-restore` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | BackupRestoreVersion, BackupRestore, SnapshotKind, Snapshot, RetentionPolicy, BackupOptions |
| `apps/font-viewer` | 3 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | FontViewerVersion, FontViewer, FontFamily, FontPreview, FontViewerOptions |
| `apps/football-card-game` | 85 | 0 | 0 | 0 | 98 | 0 | 94 | 0 | 5 | MatchmakingInterface, FootballChessGame, FootChess3D, AICoachingDashboard, StoreInterface, UltimateFootballCardGame, PlayerCardEditor, App, NFTCardMarketplace, GAME_MODES, RENDERING_MODES, CARD_TYPES, GameEngine, Square, GameState, GameActionType, GameAction, QUANTUM_RESEARCH_DOMAINS, simulateResearchProgress, validateMove … |
| `apps/genesis-layer` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | GenesisFinancialAccess, genesisFinancialAccess, GenesisLayerAccess |
| `apps/help-support` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | HelpSupportVersion, HelpSupport, TicketSeverity, TicketStatus, HelpTopic, SupportTicket, HelpOptions |
| `apps/on-screen-keyboard` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | KeyboardVersion, OnScreenKeyboard, KeyType, Key, KeyboardLayout, KeyboardTheme, KeyboardOptions |
| `apps/openclaw-models` | 2 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | fullRef, allModels, modelsByTier, resolveModel, selectionForTier, selectionFor, renderProviderConfig, renderAgentDefaults, validateCatalogue, tierSummary, MODEL_CATALOGUE, ModelTier, ProviderApi, ProviderStatus, ModelInput, ModelCost, CatalogModel, ProviderAuth, CatalogProvider, ModelSelection … |
| `apps/print-manager` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | PrintManagerVersion, PrintManager, JobStatus, Printer, PrintJob, PrintManagerOptions |
| `apps/quantum-ai-assistant` | 1 | 0 | 0 | 0 | 13 | 0 | 0 | 0 | 0 | createQuantumTools, simulate, bellCircuit, createQuantumAssistant, LocalQuantumModel, QuantumCircuit, QuantumAssistant, QUANTUM_DISCLAIMER, Complex, GateType, GateSpec, CircuitSpec, SimulationResult |
| `apps/screen-recorder` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | ScreenRecorderVersion, ScreenRecorder, RecordScope, RecordFormat, RecordingState, RecordingSession, RecorderOptions |
| `apps/security-center` | 3 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | SecurityCenterVersion, SecurityCenter, FirewallRule, Permission, AuditEntry, QuarantineItem, Posture, SecurityCenterOptions |
| `apps/sovereign-financial-os` | 3 | 0 | 0 | 0 | 26 | 0 | 0 | 0 | 1 | FinancialServiceImpl, financialService, FinancialService, seedChart, createSovereignFinance, SovereignFinanceService, AccountType, Side, Account, JournalLine, JournalEntry, InvoiceLine, Invoice, Budget, BankTransaction, TrialBalanceRow, TrialBalance, ProfitAndLoss, BalanceSheet, AgeingBucket … |
| `apps/update-manager` | 3 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | UpdateManagerVersion, UpdateManager, UpdateChannel, Release, InstalledVersion, UpdatePlan, UpdateManagerOptions |
| `apps/voice-assistant` | 3 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | VoiceAssistantVersion, VoiceAssistant, VoiceCommandKind, VoiceCommand, VoiceTranscript, VoiceAssistantOptions |
| `books/Architecture of Shadows Book` | 2 | 0 | 18 | 0 | 0 | 0 | 0 | 0 | 2 | check(), warn(), verify_epub(), verify_pdf(), verify_sources(), verify_content_findings(), main(), find_pandoc(), find_browser(), input_files(), yaml_list(), write_defaults(), run(), build_epub(), build_html(), build_pdf(), describe() |
| `cloud/model-gateway` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `components/AIAssistant.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | AIAssistant |
| `components/AdminPanel.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | AdminPanel |
| `components/AetherAIAssistant.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | AetheriusAI_Assistant |
| `components/AiChatView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | AiChatView |
| `components/AiHub.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | AIHub |
| `components/AiSupportAvatar.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | AiSupportAvatar |
| `components/AiWorkforceOrchestrator.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | AiWorkforceOrchestrator |
| `components/AppLauncher.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | AIAssistant |
| `components/AvatarForge.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | AvatarForge |
| `components/BlockchainExplorer.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | BlockchainExplorer |
| `components/Browser.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | Browser |
| `components/BuildChecklist.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | BuildChecklist |
| `components/CADLab.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | CADLab |
| `components/CartDrawer.tsx` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | CartDrawer, CartItem |
| `components/CodeIDE.tsx` | 1 | 0 | 0 | 0 | 2 | 0 | 2 | 0 | 0 | CodeIDE, App |
| `components/CognitiveFramework.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | CognitiveFramework |
| `components/CommandPalette.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | CommandPalette |
| `components/ComponentDetailView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | Modal |
| `components/ContextMenu.tsx` | 1 | 0 | 0 | 0 | 3 | 0 | 2 | 0 | 0 | useContextMenu, ContextMenu, ContextMenuState |
| `components/ContractExplorer.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | ContractExplorer |
| `components/CoreParadigms.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | CoreParadigms |
| `components/CourseDetail.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | CourseDetail |
| `components/CreationLab.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | CreationLab |
| `components/CreatorMarketplace.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | CreatorMarketplace |
| `components/CvBuilder.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | CvBuilder |
| `components/Dashboard.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | Dashboard |
| `components/Desktop.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | Desktop |
| `components/DesktopWidgets.tsx` | 1 | 0 | 0 | 0 | 3 | 0 | 2 | 0 | 0 | WeatherWidget, SystemWidget, CalendarWidget |
| `components/DigitalTwinEngine.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | DigitalTwinEngine |
| `components/Dock.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | LeftSidebar |
| `components/DocumentEditor.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | DocumentEditor |
| `components/DraggableOrb.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | DraggableOrb |
| `components/ECommercePlatforms.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | ECommercePlatforms |
| `components/Elearning.tsx` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | CourseCatalog, SparkIsland, ExplorerAcademy, InnovatorsForge, ScholarsNexus, LuminaryLabs |
| `components/ElearningPlatforms.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | ElearningPlatforms |
| `components/Firewall.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | Firewall |
| `components/FloatingActionButton.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | FloatingActionButton |
| `components/FolderView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | FolderView |
| `components/GameEngine.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | GameEngine |
| `components/GovernancePortal.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | GovernancePortal |
| `components/Groups.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | Groups |
| `components/HuggingFaceModelHub.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | HuggingFaceModelHub |
| `components/Icons.tsx` | 1 | 0 | 0 | 0 | 120 | 0 | 0 | 0 | 0 | AcademicCapIcon, ActivityIcon, AdjustmentsHorizontalIcon, AdjustmentsVerticalIcon, AetherialIcon, AppWindowIcon, ArchiveBoxIcon, ArrowDownIcon, ArrowDownTrayIcon, ArrowLeftIcon, ArrowLeftOnRectangleIcon, ArrowPathIcon, ArrowPathRoundedSquareIcon, ArrowRightIcon, ArrowRightOnRectangleIcon, ArrowUpCircleIcon, ArrowUpIcon, ArrowUpOnSquareIcon, ArrowsPointingOutIcon, ArrowsUpDownLeftRightIcon … |
| `components/InfrastructureControl.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | InfrastructureControl |
| `components/JobSearch.tsx` | 1 | 0 | 0 | 0 | 2 | 0 | 2 | 0 | 0 | JobsPlatform, JobSearch |
| `components/KnowledgeBase.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | KnowledgeBase |
| `components/LearningRealms.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | LearningRealms |
| `components/ManuscriptView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | ManuscriptView |
| `components/Marketplace.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | Marketplace |
| `components/MediaPlayer.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | MediaPlayer |
| `components/Members.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | Members |
| `components/MemoryNode.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | MemoryNode |
| `components/MenuBar.tsx` | 1 | 0 | 0 | 0 | 3 | 0 | 1 | 0 | 0 | MenuBar, MenuItemData, MenuData |
| `components/Messenger.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | Messenger |
| `components/Milestones.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | Milestones |
| `components/MobileHome.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | MobileHome |
| `components/MyLearning.tsx` | 1 | 0 | 0 | 0 | 3 | 0 | 1 | 0 | 0 | MyLearning, LearningAssistant, Achievements |
| `components/MyProfile.tsx` | 1 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | MyProfile |
| `components/NanoFabricator.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | NanoFabricator |
| `components/NetworkOrchestrator.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | NetworkOrchestrator |
| `components/NotificationCenter.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | NotificationCenter |
| `components/OnboardingWizard.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | OnboardingWizard |
| `components/PDFExporter.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | PDFExporter |
| `components/PersonalAI.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | PersonalAI |
| `components/PhotoEditor.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | PhotoEditor |
| `components/PlaceholderView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | PlaceholderView |
| `components/ProductPage.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | ProductPage |
| `components/ProviderStatus.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | ProviderStatus |
| `components/QuantumDNACore.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | QuantumDNACore |
| `components/QuantumNeuralNetwork.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | QuantumNeuralNetwork |
| `components/RepoStructureView.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | RepoStructureView |
| `components/RightSidebar.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | RightSidebar |
| `components/RoboticsControl.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | RoboticsControl |
| `components/SettingsModal.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | SettingsView |
| `components/SheetEditor.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | SheetEditor |
| `components/SimpleAIChat.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | SimpleAIChat |
| `components/SimulationHub.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | SimulationHub |
| `components/SocialFeed.tsx` | 1 | 0 | 0 | 0 | 12 | 0 | 2 | 0 | 0 | SocialFeed, WelcomeBanner, ActivityFeedCreator, PeopleYouMayKnow, PostCard, BlogWidget, FollowingWidget, CompleteProfileWidget, SponsoredWidget, LatestUpdatesWidget, ContactsWidget, GroupsWidget |
| `components/StartMenu.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | StartMenu |
| `components/SystemArchitecture.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | SystemArchitecture |
| `components/SystemAudit.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | SystemAudit |
| `components/SystemRecommendations.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | SystemRecommendations |
| `components/SystemRequirements.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | SystemRequirements |
| `components/Taskbar.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 3 | 0 | 0 | Taskbar |
| `components/TopBar.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | TopBar |
| `components/Trading.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | Trading |
| `components/TrainingDataHub.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | TrainingDataHub |
| `components/UniversalAppRenderer.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | UniversalAppRenderer |
| `components/VideoEditor.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | VideoEditor |
| `components/VirtualAccelerator.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | VirtualAccelerator |
| `components/VirtualHardware.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | VirtualHardware |
| `components/VirtualRigBuilder.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | VirtualRigBuilder |
| `components/WidgetFrame.tsx` | 1 | 0 | 0 | 0 | 3 | 0 | 1 | 0 | 0 | WidgetFrame, WidgetSize, WidgetPlacement |
| `components/Window.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | AetherialNetworksPricing |
| `components/WindowFrame.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0 | WindowFrame |
| `components/apps` | 44 | 0 | 0 | 0 | 47 | 0 | 37 | 0 | 0 | GenesisAvatar, AvatarState, AvatarEmotion, AvatarFrame, OmniDashboard, FinanceApp, SystemMonitor, GuestOS, SocialApp, Calculator, Hypervisor, RD_HubApp, WriterApp, OmniVisualBuilder, OmniPlatformApp, ProductivityApp, Terminal, CareersApp, NotesApp, ContentGenApp … |
| `components/business` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | EnterpriseDashboard |
| `components/desktopPreferences.ts` | 1 | 0 | 0 | 0 | 18 | 0 | 0 | 0 | 0 | PREFS_EVENT, DEFAULT_DESKTOP_PREFS, DEFAULT_WIDGET_PREFS, DEFAULT_WINDOW_PREFS, DEFAULT_INPUT_PREFS, DEFAULT_GENESIS_PREFS, desktopPrefs, widgetPrefs, windowPrefs, inputPrefs, genesisPrefs, DesktopPrefs, WidgetId, WidgetPlacement, WidgetPrefs, WindowPrefs, InputPrefs, GenesisPrefs |
| `components/elearning` | 2 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | BlockchainCVView, InstructorStudio |
| `components/health` | 5 | 0 | 0 | 0 | 5 | 0 | 3 | 0 | 0 | FrequencyHealing, HealingWeb, HealthHub, NutritionGuide, BodyComposition |
| `components/iot` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | IoTMap |
| `components/ops` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | AIOpsMonitor |
| `components/quantum` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | QuantumCircuitDesigner |
| `components/settings` | 25 | 0 | 0 | 0 | 29 | 0 | 26 | 0 | 0 | StylusSettings, GeneralSettings, MouseSettings, NetworkSettings, NotificationsSettings, PlaceholderSettings, DateTimeSettings, ApplicationsSettings, CloudSyncSettings, SettingsView, SoundsSettings, LanguageSettings, WindowSettings, DesktopSettings, GenesisSettings, DisplaySettings, InputSettings, WallpaperSettings, AccessibilitySettings, SettingsHome … |
| `components/social` | 2 | 0 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | WatchView, CommunityView |
| `components/trading` | 15 | 0 | 0 | 0 | 15 | 0 | 7 | 0 | 0 | Staking, LearnAndEarn, TradingBots, CryptoGames, TradingNews, Wallet, CopyTrading, Markets, AdvancedChart, Lending, Swap, AiTradingTools, MarketBubbles, UnifiedTerminal, AiScanner |
| `docs/absorbed` | 32 | 8 | 53 | 75 | 0 | 0 | 0 | 0 | 0 | parse_arguments(), main(), QVASystem, ConfigManager, InterfaceManager, APIServer, create_api_server(), BlockchainManager, AIOrchestrator, should_skip_file(), get_file_hash(), find_target_directory(), create_directory_structure(), copy_file(), process_repository(), QuantumProcessor, check_env_vars(), run_pre_deploy_tasks(), initialize(), analyze_logs() … |
| `docs/manuscript.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | manuscriptMarkdown |
| `docs/masterSpec.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | masterSpecMarkdown |
| `docs/omniagent-reference.provenance.test.ts` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `docs/workspace-hygiene.test.ts` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `frontend/src` | 3 | 0 | 0 | 0 | 5 | 0 | 3 | 0 | 1 | QuantumNeuralNetwork, QuantumBrowser, quantumBackend, QuantumTaskResult, ChainStatus |
| `genesis/genesis-financial-integration.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | genesisFinancial, GenesisFinancialFunction |
| `genesis/genesis-trading-integration.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | genesisTrading, GenesisTradingFunction |
| `kernel/compute` | 17 | 23 | 65 | 55 | 0 | 0 | 0 | 0 | 1 | test_unified_selftest_passes(), test_capabilities_are_honest(), test_execute_dispatch(), test_unknown_operation_rejected(), test_no_phantom_hardware_claims(), test_every_reported_backend_matches_capability_report(), test_architecture_preflight_labels_without_device_claims(), test_backend_lookup_and_unknown_rejected(), ref_dot(), test_known_dot(), test_random_dot_matches_reference(), test_linear_matches_reference(), test_padding_masked(), test_invalid_binary_domain_rejected(), test_float_words_rejected(), test_shape_mismatch_rejected(), test_zero_annihilates(), test_negation_flips_sign(), test_invalid_ternary_domain_rejected(), test_overlap_guard() … |
| `legacy-imports/Aetherial` | 635 | 157 | 849 | 517 | 957 | 45 | 540 | 619 | 8 | EdgeComputeManager, VoiceInteractionService, SecurityManager, InputSanitizer, MLService, websocket_endpoint(), SecureAudioChannel, VisualizationHandler, BlenderHandler, OpenSCADHandler, TestAIEngine, TestSecurity, ai_engine(), security_manager(), OpenAIService, Block, OrdinalProtocol, BlockchainNetwork, MeshNetwork, Node … |
| `legacy-imports/Niche_platform` | 120 | 0 | 0 | 0 | 236 | 0 | 97 | 108 | 6 | users, auth_tokens, user_connections, user_preferences, user_activity, chat_rooms, chat_room_members, chat_messages, chat_message_reactions, chat_read_status, call_sessions, call_participants, chatbot_conversations, chatbot_messages, qa_questions, qa_answers, qa_votes, external_platforms, user_external_links, business_external_links … |
| `legacy-imports/QVA-merged` | 20 | 7 | 10 | 75 | 0 | 0 | 0 | 0 | 0 | parse_arguments(), main(), QVASystem, ConfigManager, InterfaceManager, APIServer, create_api_server(), BlockchainManager, AIOrchestrator, should_skip_file(), get_file_hash(), find_target_directory(), create_directory_structure(), copy_file(), process_repository(), QuantumProcessor |
| `legacy-imports/Veyra` | 1471 | 2909 | 2142 | 9045 | 60 | 0 | 50 | 46 | 20 | param(), keys(), foreach(), elseif(), Write-Status, Test-Command, Install-IfNotPresent, Show-Banner, Show-Help, Test-Prerequisites, Initialize-Environment, Install-Dependencies, Invoke-Tests, Start-Services, vehicles, mileage_log, fuel_log, subscriptions, bills, dust_conversions … |
| `legacy-imports/Web-platform-with-E-commerce-E-learning-social-media-job-hunting-post-articles-blockchain-ai` | 40 | 0 | 0 | 0 | 49 | 0 | 21 | 0 | 0 | MarketplaceService, IntegratedWordPressSystem, EnhancedPlatform, EnhancedMarketplace, SocialFeatures, LiveStream, IntegratedPlatform, CacheService, CacheError, CacheInitializationError, CacheOperationError, CacheStoreNotFoundError, DisputePreventionSystem, AISystem, DatabaseService, DisputeAnalytics, LearningManagementSystem, LearningPlatform, TechnicalViewer, RiskAnalysisSystem … |
| `legacy-imports/aetherial-platform` | 688 | 13 | 23 | 60 | 1795 | 444 | 637 | 26 | 89 | GENESIS_DNA, expressDNA, replicateDNA, evolveDNA, Gene, PlatformDNA, users, posts, courses, products, defineConfig, config, foreach(), testRequest, createTestUser, getAuthToken, TestApp, setupTestApp, createTestModule, async … |
| `legacy-imports/aetherium` | 390 | 689 | 605 | 2735 | 95 | 6 | 88 | 18 | 17 | AetheriumMissingAnalysis, main(), AutonomousProductionLauncher, defineConfig, AetheriumDeploymentOrchestrator, CleanupHandler, find_available_port(), create_cleanup_page(), open_browser_delayed(), H, InteractiveHandler, find_port(), generate_ai_response(), Handler, InteractivePlatformHandler, create_ui_file(), generate_response(), AetheriumHandler, start_server(), showcase_cleanup() … |
| `legacy-imports/self-building-ai` | 12 | 1 | 43 | 0 | 0 | 0 | 0 | 0 | 0 | check_env_vars(), run_pre_deploy_tasks(), main(), initialize(), analyze_logs(), generate_fix(), apply_fix(), self_iterate(), Item, load_model(), read_root(), fix_error(), train_model(), predict(), get_items(), add_subscription(), get_subscriptions(), get_db(), setup_logging(), log_error() … |
| `migrations/consolidated` | 152 | 0 | 0 | 0 | 427 | 11 | 98 | 0 | 27 | MatchmakingInterface, FootballChessGame, FootChess3D, AICoachingDashboard, StoreInterface, UltimateFootballCardGame, PlayerCardEditor, App, NFTCardMarketplace, GAME_MODES, RENDERING_MODES, CARD_TYPES, GameEngine, Square, GameState, GameActionType, GameAction, QUANTUM_RESEARCH_DOMAINS, simulateResearchProgress, validateMove … |
| `migrations/consolidation-2026-12-25` | 2 | 1 | 9 | 15 | 0 | 0 | 0 | 0 | 0 | safe_rel(), inside(), no_symlink_components(), validate_manifest(), verify_archive(), verify(), main(), TestVerifier, make_archive(), write_repo() |
| `migrations/history-backups` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sha1_blob(), safe_join(), load(), main() |
| `native/aether-boot` | 4 | 0 | 10 | 0 | 0 | 0 | 0 | 7 | 0 | ticks(), serial_emit(), serial_emit_u32(), poll_event(), IdtPointer, PendingEvent, syscall_count(), syscall_last_nr(), DescriptorTablePointer, TssArea, SerialOut, sched_yield(), run_demo(), switches(), task_done(), AlignedStack, FxArea |
| `native/aether-boot-logic` | 19 | 0 | 120 | 0 | 0 | 0 | 0 | 83 | 0 | summarize(), MemoryKind, Descriptor, MapSummary, new(), set_default_decision(), add_grant(), revoke_grant(), add_role(), assign_role(), revoke_role(), evaluate(), Subject, Condition, Decision, PermissionId, RoleId, ResourceId, Grant, Role … |
| `native/kernel` | 13 | 0 | 57 | 0 | 0 | 0 | 0 | 11 | 0 | param(), Invoke-Checked, aether_gate_desc, aether_pic_remap, aether_task, aether_scheduler, aether_task_state, aether_syscall6(), aether_syscall(), aether_memmap_request, aether_message_header, aether_workspace_request, aether_kv_request, aether_event, test_kernel_code_descriptor(), test_kernel_data_descriptor(), test_user_code_descriptor(), test_user_data_descriptor(), test_star_routes_syscall_and_sysret(), test_tss_descriptor_round_trips_base() … |
| `native/scripts` | 3 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 2 | pick(), main(), build_fat16(), read_dir(), cluster_chain(), read_file() |
| `orchestration/app-automation` | 2 | 0 | 0 | 0 | 9 | 0 | 0 | 0 | 0 | classify, appId, automationFor, collectShortcuts, parseShortcutText, loadRegistry, CATEGORIES, AUTOMATION_MODES, validateUrl |
| `orchestration/free-compute` | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `orchestration/hive` | 5 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 4 | hive, HIVE_URL, startHive |
| `orchestration/model-router` | 2 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 11 | isZeroPriced, openRouterFreeModels, ollamaModels, openAiStyleModels, googleModels, githubModels, discoverFreeModels, loadDiscoveredModels, mergeProviderModels, DISCOVERY_VERSION, startRouter |
| `orchestration/supervisor` | 1 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | loadRegistry, supervisorStatus, acquireSupervisor, releaseSupervisor, renderHandoffBrief, handoffSupervisor, supervisorPlan |
| `public/sw.js` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `research/build81` | 3 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | main(), _decode(), flatten(), collect(), find_extruder_def(), chunked(), build_inp(), parse_dat(), run() |
| `research/build83` | 9 | 0 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | parse_gcode(), simulate(), main(), gen_gcode(), validate(), solve(), exact(), build_dxf(), write_dxf(), write_svg(), write_grbl(), validate_gcode(), read_ply_binary(), write_ply(), purge(), build_part(), texture(), scene_setup(), render() |
| `research/build84` | 3 | 1 | 14 | 4 | 0 | 0 | 0 | 0 | 0 | Harness, write_blob(), file_sha256(), pack_low_bits(), codebook_quantise(), codebook_residual(), sym_quantise(), build_corpus(), eff_bits(), main(), save_arrays(), apply_uniform(), apply_codebook(), restore() |
| `research/build85` | 13 | 7 | 36 | 17 | 0 | 0 | 0 | 0 | 0 | normalise(), main(), QuantumProgram, ExecutionResult, LocalStatevectorBackend, RemoteQPUBackend, _rx(), _apply_1q(), _apply_cnot(), _apply_toffoli(), probs_of(), check(), ref_dot(), _u64(), pack_bits(), _popcount_words(), bin_dot(), bin_linear(), bin_linear_vec(), bin_linear_loop() … |
| `research/build86` | 9 | 2 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | env(), RoutingResult, always_binary(), static_lookup(), task_type_rule(), fixed_priority(), adaptive_router(), make_dummy_tasks(), run_eval(), ComputeDevice, _have(), discover(), vm_b_inventory(), main(), check(), taxonomy_for(), identify_weak_capability(), proposer_generate_task(), solver_attempt(), verifier_deterministic() … |
| `research/lm-compression` | 6 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | pack_uniform(), main(), rtn_quantize(), quantize_state_dict(), codebook_state_dict(), evaluate(), rss_mb(), run() |
| `scripts/acceptance.ts` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | currentFingerprint, collect, CollectionReport |
| `scripts/backfill-manifest-status.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/collect-python-sbom.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | normalise(), requirement_name(), installed(), dependency_names(), license_of(), main() |
| `scripts/fix-app-templates.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/generate-app-catalogue.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | getCatalogueEntry, listAetheriusSlices, APP_CATALOGUE, CatalogueEntry |
| `scripts/generate-pwa-icons.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/generate-tauri-icons.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/import_requirements.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | q(), main() |
| `scripts/keepass.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 2 | _open(), _find(), _backup(), cmd_inventory(), cmd_compact(), cmd_get(), cmd_exec(), cmd_update(), cmd_add(), cmd_verify(), main() |
| `scripts/migration-manifest.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/normalise-apps.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/platform-preflight.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/release-gate.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/release-sbom.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/repair-manifest-quotes.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/smoke-windows-runtime.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/start-ide-stack.ps1` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 5 | 1 | param(), foreach(), Say, Port-Listening, Wait-For, Wait-ForModels, Find-GenesisKernel |
| `scripts/sync-app-tsconfig.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/sync-smoke.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |  |
| `scripts/update-implemented-manifests.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/verify-pwa.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/verify-rollback.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |  |
| `services/AetheriusKernel.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | Kernel, MemoryEntry |
| `services/QuantumBackendService.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | quantumBackend |
| `services/RigService.ts` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | componentDatabase, rigService, RigState, HardwareComponent, ComponentType |
| `src-tauri/src` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | run() |
| `src/ai` | 3 | 0 | 0 | 0 | 20 | 0 | 0 | 0 | 0 | getRuntimeGeminiKey, setRuntimeGeminiKey, hasRuntimeGeminiKey, getOllamaUrl, getPreferredProvider, RuntimeAiConfig, listLocalModels, chooseLocalModel, chatWithLocalModel, LocalChatMessage, LocalChatOptions, LocalChatResult, probeLocalOllama, probeGenesisServer, probeAgentBridge, chatWithProvider, ProviderId, ProviderMessage, ProviderResult, ProviderState … |
| `src/analysis` | 3 | 0 | 0 | 0 | 54 | 0 | 0 | 0 | 0 | b, React, a, leaf, classifyFile, buildProjectLanguageGraph, unresolvedReferences, unclassifiedFiles, dependentsOf, LanguageGraphError, FILE_FAMILIES, NODE_KINDS, PROJECT_RELATIONS, RESOLUTION_RULES, UNRESOLVED_REASONS, FileFamily, NodeKind, ProjectRelation, ResolutionRule, UnresolvedReason … |
| `src/apps` | 4 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | getCatalogueEntry, listAetheriusSlices, APP_CATALOGUE, CatalogueEntry, findShellEntry, SHELL_REGISTRY, ShellRegistryEntry, getApp, listApps, APPLICATIONS, AppStatus, AppEntry |
| `src/context` | 4 | 0 | 0 | 0 | 33 | 0 | 0 | 0 | 0 | resolveLayers, LAYERS, LAYER_SPECS, LayerId, Backing, LayerSpec, TaskRecord, ProjectRecord, DocRecord, LayerDeps, ContextRequest, LayerStatus, LayerResult, budgetContext, TokenizerRuntime, BudgetLayer, BudgetInput, BudgetStatus, LayerTokenReport, TokenBudgetReport … |
| `src/eval` | 15 | 0 | 0 | 0 | 141 | 0 | 0 | 0 | 0 | datasetVersionRef, assessDatasetVersion, deprecateDatasetVersion, listDeprecations, queryFreshness, FRESHNESS_STATES, SATURATION_STATES, VERSION_LIFECYCLE_STATES, FreshnessState, SaturationState, VersionLifecycleState, FreshnessSaturationPolicy, FreshnessProblem, AssessmentRequest, DeprecationRecord, VersionAssessment, DeprecationProblem, FreshnessQuery, scorePositionSensitivity, declareStrategy … |
| `src/events` | 1 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | epochMs, validateEnvelope, canonicalEnvelope, envelopeSchedulerEvent, envelopeRealtimeEvent, envelopeWorkflowEvent, envelopeStewardReport, envelopeBridgeAction, EVENT_DOMAINS, EventDomain, EventEnvelope, EnvelopeProblem |
| `src/files` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | createFilesProvider, FileEntry |
| `src/genesis` | 9 | 0 | 0 | 0 | 116 | 0 | 0 | 0 | 0 | assertObservation, reliabilityBins, binIndex, computeMetrics, reliabilityCurve, riskCoverageCurve, applyTemperature, fitTemperatureScaling, fitIsotonic, buildCalibrationReport, CalibrationError, NOT_FITTED_REASONS, FITTED_ENDPOINT_EPSILON, CalibrationTechnique, NotFittedReason, CalibrationProblemCode, CalibrationObservation, CalibrationMetrics, ReliabilityBin, RiskCoveragePoint … |
| `src/main.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 6 | 0 | 0 | AppWindow |
| `src/monitoring` | 2 | 0 | 0 | 0 | 24 | 0 | 0 | 0 | 0 | subscribe, streamProgress, evaluateAlerts, composeWorkView, MonitorError, THRESHOLD_OPERATORS, RUN_THRESHOLD_FIELDS, ROUTINE_THRESHOLD_FIELDS, MonitorProblemCode, ThresholdOperator, RunThresholdField, RoutineThresholdField, ThresholdRule, WorkSubscription, ProgressFrame, RunSummaryView, RoutineSummaryView, Alert, StreamResult, WorkView … |
| `src/network` | 2 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | registerNode, levelOf, grantMembership, revokeGrant, membershipOf, childrenOf, grandchildrenOf, ancestorsOf, descendantsOf, validateHierarchy, HierarchyError, LEVELS, MAX_DEPTH, HierarchyProblemCode, LevelName, MembershipState, NetworkNode, MembershipGrant, GrantInput, MembershipStatus … |
| `src/placement` | 2 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | decidePlacement, WorkloadKind, PlacementRequest, PlacementVerdict, PlacementDecision, BackendAvailability |
| `src/policy` | 2 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | classifyProtection, effectiveDecision, activateProfile, revokeProfile, OWNER_FULL_CONTROL_V1, OwnerCapabilityV1, ProtectionClass, ProtectionFlags, ProfileState, OwnerProfileRecord, DecisionReason, EffectiveDecision, DecisionInput, ActivationInput |
| `src/programme` | 44 | 0 | 0 | 0 | 378 | 0 | 0 | 0 | 4 | groupTodos, countTodos, generateTodoReport, TODO_STATUSES, TodoStatus, TodoGroup, TodoCounts, proposalIdFor, proposalVersionRef, proposalStateId, buildProposal, validateProposal, registerProposal, proposalDecision, listProposals, proposalsByStage, proposalsByProposer, proposalsByRequirement, proposalsByTarget, proposalsByEvidence … |
| `src/providers` | 26 | 0 | 0 | 0 | 125 | 0 | 0 | 0 | 1 | createComputeProvider, ComputeSignals, ComputeSampler, createGenesisProvider, isValidMetric, validateBenchmark, BenchmarkStore, BenchmarkSource, BenchmarkRecord, OllamaAdapter, FetchFn, validateInvokeRequest, invokeRoute, AdapterRegistry, InvokeMessage, InvokeRequest, InvokeUsage, InvokeErrorCode, InvokeFailure, InvokeResult … |
| `src/realtime` | 5 | 0 | 0 | 0 | 44 | 0 | 0 | 0 | 0 | assertChannel, assertEventShape, assertSubscriber, TransportError, LogEvent, Subscriber, TransportErrorCode, createStore, enqueue, drainEligible, markSent, acknowledge, retryEligible, expireSweep, dropMessage, fragmentData, reassembleGroup, packData, unpackData, verifyPayload … |
| `src/relay` | 2 | 0 | 0 | 0 | 12 | 0 | 0 | 0 | 0 | RelayCache, FetchUpstream, RelayResult, repoAllowed, tokenCoversRepos, validateRelayPolicy, RelayError, RelayToken, IdentityQuota, RelayPolicy, CacheEntry, RelayErrorCode |
| `src/release` | 4 | 0 | 0 | 0 | 34 | 0 | 0 | 0 | 0 | parseSemver, compareSemver, semverToString, recordPackage, PackagingError, PackagingProblemCode, SemVer, PackageArtifact, PlanStep, InstallPlan, UpdatePlan, RollbackPlan, UninstallPlan, ReleasePackage, AttestationLookup, RecordPackageInput, buildProfile, derivedRates, measuredCount, DeploymentProfileError … |
| `src/reputation` | 1 | 0 | 0 | 0 | 11 | 0 | 0 | 0 | 0 | validateAction, rateSubject, rateAll, ReputationError, ACTION_OUTCOMES, ATTRIBUTIONS, ReputationProblemCode, ActionOutcome, Attribution, ContributionAction, ReputationView |
| `src/runners` | 5 | 0 | 0 | 0 | 45 | 0 | 0 | 0 | 0 | transition, teardownOwed, requireTornDown, LocalDirectoryRunner, SshRunner, ContainerRunner, RunnerError, RunnerKind, IsolationNetwork, IsolationFilesystem, Isolation, WorkspaceSpec, RunSpec, RunState, RunEventKind, RunEvent, RunRecord, RunnerErrorCode, RunnerCapabilities, Runner … |
| `src/scheduler` | 5 | 0 | 0 | 0 | 23 | 0 | 0 | 0 | 0 | validateSchedule, dueOccurrences, occurrenceKey, DEFAULT_MISFIRE_AFTER_MS, RoutineScheduler, RoutineBinding, StartRunFn, TickReport, SchedulerError, Clock, ScheduleKind, Schedule, MisfirePolicy, AetheriusEvent, EventTrigger, ActivationState, Activation, SchedulerState, SchedulerErrorCode, validateTrigger … |
| `src/search` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | searchApps, searchAll, SearchHit, MatProvider |
| `src/services` | 3 | 0 | 0 | 0 | 33 | 0 | 0 | 0 | 0 | assertServiceContract, canonicalServiceRegistry, unboundServicePrimitives, ServiceContractError, ServiceContractRegistry, SERVICE_CONTRACT_VERSION, SERVICE_PRIMITIVES, CANONICAL_SERVICE_CONTRACTS, ServicePrimitive, ServiceAccess, ServiceAuthority, ServiceEvidence, ServiceOperation, ServiceAdapterBinding, ServiceContract, ServiceContractProblemCode, declareService, planStartOrder, planStopOrder, transitionState … |
| `src/settings` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | validateSettings, SettingsStore, DEFAULT_SETTINGS, ThemeName, ShellSettings, SettingsStorage |
| `src/state` | 13 | 0 | 0 | 0 | 103 | 0 | 0 | 0 | 0 | seedAcceptanceRecord, loadAcceptanceState, saveAcceptanceState, applyTransitionAndSave, publishAndSave, deriveProgrammeReport, invalidateAndSave, formatProgrammeReport, ACCEPTANCE_STATE_ID, ACCEPTANCE_STATE_KIND, ACCEPTANCE_SCHEMA_VERSION, AcceptanceStatePayload, AcceptanceRecord, AcceptanceLoad, SaveGateOptions, PublishOptions, ProgrammeReport, migrateEnvelope, Migration, isArtifactClass … |
| `src/steward` | 10 | 0 | 0 | 0 | 37 | 0 | 0 | 0 | 0 | validateStewardStepDef, StewardReviewExecutor, parseCommand, authorizeCommand, evaluateReadiness, reportStateId, StewardReportStore, upsertMarker, readMarker, StewardError, StewardErrorCode, FindingSeverity, ReviewFinding, ReadinessVerdict, Readiness, ReviewTarget, StewardTrigger, StewardReport, CommandVerb, MaintainerCommand … |
| `src/supply` | 2 | 0 | 0 | 0 | 17 | 0 | 0 | 0 | 0 | recordArtifact, createRegistry, addRecord, coverageByDomain, SupplyError, ARTIFACT_DOMAINS, COMPONENT_ORIGINS, DIGEST_ALGORITHM, SupplyProblemCode, ArtifactDomain, ComponentOrigin, SbomComponent, ArtifactRecord, ProvenanceRecord, RecordArtifactInput, AttestationRegistry, DomainCoverage |
| `src/toolchain` | 2 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | deriveAvailability, createToolchainRegistry, recordTool, findTool, toolsOfKind, requireSingleTool, summarizeInventory, auditAgainstRegisteredScope, ToolchainError, TOOL_KINDS, UNAVAILABLE_REASONS, TOOL_LOOKUP, ToolKind, UnavailableReason, ToolLookup, VersionFact, PathFact, ToolEntry, ToolchainRegistry, ToolchainProblemCode … |
| `src/workers` | 6 | 0 | 0 | 0 | 44 | 0 | 0 | 0 | 0 | validateWorkerProfile, projectSpawnTemplate, profileSchedulability, WorkerProfileRegistry, TERMINATION_CONDITIONS, TerminationCondition, ModelRequirements, ProfileBudget, ProfileWorkspace, WorkerProfile, ProfileProblem, SpawnProjection, ProfileDeps, Schedulability, emptySpine, openBranch, assertBranchOutput, mergeBranch, closeBranch, SpineError … |
| `src/workflows` | 16 | 0 | 0 | 0 | 103 | 0 | 0 | 0 | 0 | validateRoutine, routineFor, validateModelStepDef, ModelInvokeExecutor, ModelRouteContext, SkillLifecycle, LifecycleOptions, assessDirective, DirectiveSpec, DirectiveContext, FieldStatus, FieldCoverage, DirectiveAssessment, parseWorkflowRef, validateWorkflow, ExecutorRegistry, StepOutcome, ExecContext, StepExecutor, WorkflowRuntime … |
| `tests/accessibility-fixtures.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | accessibilityFixtures, AccessibilityFixture |
| `tests/security-audit.ts` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | SecurityAudit, securityAudit, AuditRecord, SecurityRule |
| `tests/test_adobe_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AdobeBaselineTests |
| `tests/test_ai_model_registry.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AIModelRegistryTests |
| `tests/test_alternative_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AlternativeOsBaselineTests |
| `tests/test_amazon_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AmazonEcosystemBaselineTests |
| `tests/test_app_chain_nostr_integration.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | AppRouteTests |
| `tests/test_apple_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AppleBaselineTests |
| `tests/test_architecture_registry.py` | 1 | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | ArchitectureRegistryTests, rec() |
| `tests/test_audf_fabric.py` | 1 | 2 | 2 | 13 | 0 | 0 | 0 | 0 | 0 | Clock, TestAudfFabric, ev(), allow() |
| `tests/test_audf_protocols.py` | 1 | 1 | 4 | 6 | 0 | 0 | 0 | 0 | 0 | TestAudfProtocols, nostr_descriptor(), digest(), manifest(), policy() |
| `tests/test_audf_security.py` | 1 | 2 | 6 | 30 | 0 | 0 | 0 | 0 | 0 | Clock, TestAudfSecurityRemediation, digest(), update_manifest(), update_policy(), protocol_registry(), allow(), event() |
| `tests/test_audf_security_round2.py` | 1 | 2 | 3 | 15 | 0 | 0 | 0 | 0 | 0 | FixedClock, TestAudfSecurityRound2, descriptor(), registry(), record() |
| `tests/test_autodesk_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AutodeskBaselineTests |
| `tests/test_autonomous_systems_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AutonomousSystemsBaselineTests |
| `tests/test_blockchain_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | BlockchainBaselineTests |
| `tests/test_bsd_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | BsdBaselineTests |
| `tests/test_canonical_architecture.py` | 1 | 1 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | TestCanonicalArchitecture |
| `tests/test_claude_ai_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | ClaudeEcosystemBaselineTests |
| `tests/test_communication_service.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | PublicKeyCryptoTests, CommunicationServiceTests |
| `tests/test_cross_chain_consensus_sim.py` | 1 | 1 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | CrossChainTests, setup() |
| `tests/test_cybersecurity_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | CybersecurityBaselineTests |
| `tests/test_ecosystem_governance.py` | 1 | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | EcosystemGovernanceTests, rec() |
| `tests/test_estate_architecture_mapper.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | MapperTests |
| `tests/test_estate_protocols.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | ProtocolTests |
| `tests/test_game_engine_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | GameEngineBaselineTests |
| `tests/test_generative_protocols.py` | 1 | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | GenerativeProtocolTests |
| `tests/test_google_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | GoogleBaselineTests |
| `tests/test_governance_policy.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | GovernanceTests |
| `tests/test_graphics_engine_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | GraphicsEngineBaselineTests |
| `tests/test_grok_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | GrokEcosystemBaselineTests |
| `tests/test_harmonyos_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HarmonyBaselineTests |
| `tests/test_hermes_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HermesBaselineTests |
| `tests/test_ibm_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IbmEcosystemBaselineTests |
| `tests/test_iot_robotics_ml_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IoT_Robotics_ML_BaselineTests |
| `tests/test_linux_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | LinuxBaselineTests |
| `tests/test_manus_ai_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | ManusAiBaselineTests |
| `tests/test_mesh_network.py` | 1 | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | MeshNetworkTests |
| `tests/test_microsoft365_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | Microsoft365BaselineTests |
| `tests/test_microsoft_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | MicrosoftBaselineTests |
| `tests/test_nostr_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | NostrOsBaselineTests |
| `tests/test_omarchy_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | OmarchyBaselineTests |
| `tests/test_onboarding_network_id.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | OnboardingTests |
| `tests/test_openai_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | OpenAIEcosystemBaselineTests |
| `tests/test_opencode_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | OpenCodeBaselineTests |
| `tests/test_os_kernel_sim.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | KernelTests |
| `tests/test_private_message_service.py` | 1 | 1 | 2 | 6 | 0 | 0 | 0 | 0 | 0 | PrivateMessageTests, enc(), dec() |
| `tests/test_private_nostr_envelope.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | PrivateEnvelopeTests |
| `tests/test_quantum_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | QuantumOsBaselineTests |
| `tests/test_resource_fabric.py` | 1 | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | ResourceFabricTests, fabric() |
| `tests/test_samsung_ecosystem_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | SamsungBaselineTests |
| `tests/test_smart_network.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | SmartNetworkTests |
| `tests/test_sound_engine_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | SoundEngineBaselineTests |
| `tests/test_ternary_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | TernaryBaselineTests |
| `tests/test_universal_os_master_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | UniversalOsMasterBaselineTests |
| `tests/test_video_engine_os_baseline.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | VideoEngineBaselineTests |
| `tools/abstract_chatgpt_genesis.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | normalise(), main() |
| `tools/abstract_conversations.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | load_index(), read_thread(), summarise(), main() |
| `tools/adobe_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/ai_model_registry.py` | 1 | 3 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | RegistryError, ModelType, LearningParadigm, model_types(), learning_paradigms(), get_model_type(), get_paradigm(), validate_registry(), coverage_summary() |
| `tools/alternative_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/amazon_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/analyse_github_repos.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | gh(), fetch_all(), fetch_readmes(), tokens(), pick(), score(), classify(), licence_verdict(), main() |
| `tools/app_chain_nostr_integration.py` | 1 | 4 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | IntegrationError, SimulatedChainTransport, SimulatedNostrTransport, AppIntegrationRouter |
| `tools/apple_ecosystem_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/architecture_registry.py` | 1 | 2 | 3 | 6 | 0 | 0 | 0 | 0 | 0 | ArchitectureRegistryError, ArchitectureCrosswalk, validate_catalog(), namespace_of(), crosswalk_record() |
| `tools/assess_predecessor.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | annotation_names(), module_bindings(), has_future_annotations(), stub_bodies(), assess_module(), main() |
| `tools/assess_projects.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | walk_project(), assess(), main() |
| `tools/audf_fabric.py` | 1 | 13 | 11 | 66 | 0 | 0 | 0 | 0 | 0 | FabricError, FrozenDict, FrozenList, _FileLock, Event, LocalEventStore, ProtocolAdapter, FunctionAdapter, FabricRouter, LWWMap, CapabilityGrant, HmacEventAuthenticator, HmacReceiptVerifier, _path_thread_lock(), _freeze(), _finite_json(), _canonical(), _sha256(), _atomic_write(), _check_parent_verified() … |
| `tools/audf_protocols.py` | 1 | 9 | 10 | 37 | 0 | 0 | 0 | 0 | 0 | ProtocolError, FrozenDict, _FileLock, EndpointPolicy, ProtocolDescriptor, ProtocolRegistry, ServiceRecord, ServiceDirectory, UpdatePolicy, _path_thread_lock(), _semver(), _finite_number(), _canonical_bytes(), _integrity_digest(), _atomic_write_json(), _validate_endpoint(), negotiate_protocol(), verify_artifact_bytes(), verify_update_manifest() |
| `tools/audit_registry.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `tools/autodesk_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/autonomous_systems_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/blockchain_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/bsd_os_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/build_branch_matrix.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), api(), main() |
| `tools/build_credential_exposure_report.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), scan_tree(), scan(), main() |
| `tools/build_fork_routing.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | quote(), yaml_dump(), programme_names(), main() |
| `tools/build_obsolescence_register.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | git(), classify_repository(), main() |
| `tools/build_predecessor_capability_matrix.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | measure(), aetherial_platform_areas(), build(), _area_measure(), _area_matches(), main() |
| `tools/build_predecessor_register.py` | 1 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | gh_json(), live_facts(), gates_for(), _load(), capture_facts(), exposure_facts(), matrix_facts(), _files_under(), _licence_of(), measure_tree(), build_entry(), _state_for(), validate(), main() |
| `tools/build_workforce_lanes.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), git_facts(), ci_facts(), open_work(), write_set_conflicts(), main() |
| `tools/canonical_architecture.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | validate_registry(), validate_file(), main() |
| `tools/capture_ide_live_state.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | get(), emit() |
| `tools/capture_predecessor.py` | 1 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), sha256_of(), gh_json(), capture_metadata(), capture_github_context(), remove_tree(), capture_git(), restore_drill(), secret_scan(), _count_findings(), scan_tree(), main() |
| `tools/catalogue_programme.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | families_for(), looks_like_project(), scan_local_projects(), os_walk(), load_repos(), main() |
| `tools/claude_ai_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/communication_service.py` | 1 | 7 | 0 | 29 | 0 | 0 | 0 | 0 | 0 | CommunicationError, TransportError, TransportEndpoint, TransportManager, CallRecord, CommunicationHub, SecureCommClient |
| `tools/cross_chain_consensus_sim.py` | 1 | 5 | 1 | 13 | 0 | 0 | 0 | 0 | 0 | ConsensusError, Block, Chain, Message, CrossChainConsensus, _h() |
| `tools/cybersecurity_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/ecosystem_governance.py` | 1 | 4 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | GovernanceError, RequirementRecord, CanonicalAuthorityRegistry, RequirementRegistry, default_authority_registry() |
| `tools/estate_activation.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | load(), validate(), simulate(), fetch(), local_port_open(), live(), main() |
| `tools/estate_architecture_mapper.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | classify_tool(), count_test_defs(), scan(), render_markdown(), main() |
| `tools/estate_protocols.py` | 1 | 3 | 16 | 6 | 0 | 0 | 0 | 0 | 0 | LedgerRecord, EvidenceLedger, OnionPacket, _inv(), _pt_add(), _pt_mul(), _lift_x(), _tagged_hash(), _b32(), schnorr_pubkey(), schnorr_sign(), schnorr_verify(), nostr_event_id(), sign_nostr_event(), verify_nostr_event(), canonical_json(), _sim_encrypt(), build_simulated_onion(), peel_simulated_onion() |
| `tools/extract_codex_history.py` | 1 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | 1 | redact(), codex_home(), iso_ms(), ro_connect(), extract_text(), command_line(), changed_paths(), iter_threads(), iter_items(), thread_is_root(), summarise_thread(), main() |
| `tools/fork_provenance_ingest.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 1 | api_get(), main() |
| `tools/game_engine_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/generate_application_registry.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 1 | categorise(), shortcut_targets(), installed_apps(), tool_folders(), yaml_escape(), main() |
| `tools/generate_gap_registry.py` | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | _find_genesis(), read_tsv(), find_requirement(), requirement_status(), implementation_for(), tests_for(), yaml_escape(), main() |
| `tools/generate_programme_registers.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | project_root(), own_files(), scan_capabilities(), yaml_dump(), main() |
| `tools/generate_repo_registry.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | fetch_repos(), axis_for(), yaml_escape(), main() |
| `tools/generate_source_registry.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | _is_third_party_archive(), sha256_of(), classify(), clean_text(), title_of(), scope_for(), iter_documents(), yaml_escape(), main() |
| `tools/generative_protocols.py` | 1 | 2 | 17 | 15 | 0 | 0 | 0 | 0 | 0 | ProtocolError, AIProtocolEngine, _chunk(), make_png(), _wav_bytes(), make_sound(), make_music(), _gif_lzw(), make_gif(), make_dxf(), _normal(), make_stl(), make_text(), make_email(), make_code(), make_plan(), summarize_text(), classify_text(), _spec() |
| `tools/google_ecosystem_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/governance_policy.py` | 1 | 3 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | GovernanceError, Rule, PolicyEngine |
| `tools/graphics_engine_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/grok_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/harmonyos_ecosystem_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/hermes_os_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/ibm_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/import_apps_and_book.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 1 | api_json(), should_exclude(), main() |
| `tools/import_legacy_repos.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 1 | api_json(), should_exclude(), safe_member_path(), main() |
| `tools/ingest_conversation_corpus.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | clean_paths(), blocks(), is_ask(), projects_in(), assistants_in(), summarise(), read_txt_corpus(), read_chatgpt_export(), read_deepseek_export(), main() |
| `tools/ingest_external_chats.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | blocks(), is_ask(), projects_in(), main() |
| `tools/ingest_owner_material.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | read_text(), inventory(), projects_in(), extract_statements(), read_catalogue(), main() |
| `tools/iot_robotics_ml_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/knowledge_headless.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | _load(), _slug(), _sha(), _write(), _frontmatter(), generate(), main() |
| `tools/linux_ecosystem_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/manus_ai_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/mesh_network.py` | 1 | 4 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | MeshError, MeshLink, MeshNode, MeshNetwork |
| `tools/microsoft365_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/microsoft_ecosystem_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/mine_product_concepts.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | family_of(), concepts_in(), main() |
| `tools/nostr_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/omarchy_os_baseline.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | validate(), catalog(), gap_summary(), render_markdown() |
| `tools/onboarding_network_id.py` | 1 | 3 | 3 | 9 | 0 | 0 | 0 | 0 | 0 | OnboardingError, Permit, OnboardingService, make_network_id(), commit_government_id(), requires_network_id() |
| `tools/openai_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/opencode_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/os_kernel_sim.py` | 1 | 3 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | KernelError, Process, MicroKernelSim |
| `tools/private_message_service.py` | 1 | 3 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | MessageError, MessageEnvelope, PrivateMessageService |
| `tools/private_nostr_envelope.py` | 1 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | 0 | _rotl(), _quarter(), _chacha_block(), chacha20_xor(), _pubkey_x(), _shared_x(), public_key(), _shared_x_with_public(), _derive_keys(), encrypt(), encrypt_to_public(), decrypt(), decrypt_from_public(), encrypt_json(), decrypt_json() |
| `tools/programme_capabilities.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `tools/programme_projects.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `tools/promote_reconciliation_projects.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | git(), detect_build_system(), detect_commands(), yaml_quote(), build_manifest(), _wrap(), main() |
| `tools/prove_genesis_vertical_slice.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | get(), post(), stop_bridge(), start_bridge(), wait_for_bridge(), main() |
| `tools/prove_headless_supervision.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `tools/prove_ide_owner_walkthrough.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | get(), get_json(), post_json(), run_launcher(), served_title(), main() |
| `tools/prove_ide_task.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | request(), main() |
| `tools/publish_first_party_repos.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), parse_scan_report(), register_states(), main() |
| `tools/quantum_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/read_conversations_about.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | load_sources(), main() |
| `tools/resource_fabric.py` | 1 | 4 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | FabricError, AgentGrant, TaskRequest, UnifiedResourceFabric |
| `tools/restructure_workspace.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | git(), dirty_count(), ensure_gitignore(), main() |
| `tools/samsung_ecosystem_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/scan_for_secrets.py` | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | tracked_files(), is_allowed(), allowlist_reason(), scan_text(), history_blobs(), blob_contents(), commits_with_blob(), main() |
| `tools/scan_private_repos.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | sh(), live_repos(), register_states(), safe_dirname(), main() |
| `tools/scan_source_documents.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _is_third_party_archive(), scope_for(), digest_of(), main() |
| `tools/smart_network.py` | 1 | 3 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | SmartNetworkError, NetworkPath, SmartNetworkController |
| `tools/sound_engine_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/ternary_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/universal_os_master_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `tools/verify_fork_intake.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `tools/verify_research_registers.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `tools/video_engine_os_baseline.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _lines(), validate(), catalog(), gap_summary(), render_markdown() |
| `utils/soundPlayer.ts` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | soundPlayer, SoundType |

### Settings / configuration / schemas / policies (381)

`apps/Athena/build.yaml`, `apps/Athena/package.json`, `apps/Decentralized Messaging App/build.yaml`, `apps/Decentralized Messaging App/package.json`, `apps/LedgerLands/apps/api/package.json`, `apps/LedgerLands/apps/web/package.json`, `apps/LedgerLands/build.yaml`, `apps/LedgerLands/package.json`, `apps/LedgerLands/packages/aetherius-sdk/package.json`, `apps/LedgerLands/packages/auth/package.json`, `apps/LedgerLands/packages/blockchain/package.json`, `apps/LedgerLands/packages/game-ai/package.json`, `apps/LedgerLands/packages/game-engine/package.json`, `apps/LedgerLands/packages/ledger/package.json`, `apps/LedgerLands/packages/marketplace/package.json`, `apps/LedgerLands/packages/match-store/package.json`, `apps/LedgerLands/packages/matchmaking/package.json`, `apps/LedgerLands/packages/ranked/package.json`, `apps/LedgerLands/packages/shared-types/package.json`, `apps/LedgerLands/packages/tournaments/package.json`, `apps/accessibility/build.yaml`, `apps/accessibility/package.json`, `apps/aetherius-access/build.yaml`, `apps/aetherius-access/package.json`, `apps/aetherius-accessible/build.yaml`, `apps/aetherius-accessible/package.json`, `apps/aetherius-accounts/build.yaml`, `apps/aetherius-accounts/package.json`, `apps/aetherius-analytics/build.yaml`, `apps/aetherius-analytics/package.json`, `apps/aetherius-api-lab/build.yaml`, `apps/aetherius-api-lab/package.json`, `apps/aetherius-app-suite/build.yaml`, `apps/aetherius-app-suite/package.json`, `apps/aetherius-archive/build.yaml`, `apps/aetherius-archive/package.json`, `apps/aetherius-athena-athletics/build.yaml`, `apps/aetherius-athena-athletics/package.json`, `apps/aetherius-athena-health/build.yaml`, `apps/aetherius-athena-health/package.json`, `apps/aetherius-backup/build.yaml`, `apps/aetherius-backup/package.json`, `apps/aetherius-bio-lab/build.yaml`, `apps/aetherius-bio-lab/package.json`, `apps/aetherius-broadcast/build.yaml`, `apps/aetherius-broadcast/package.json`, `apps/aetherius-browser/build.yaml`, `apps/aetherius-browser/package.json`, `apps/aetherius-business/build.yaml`, `apps/aetherius-business/package.json`, `apps/aetherius-calculator/build.yaml`, `apps/aetherius-calculator/package.json`, `apps/aetherius-calendar/build.yaml`, `apps/aetherius-calendar/package.json`, `apps/aetherius-camera/build.yaml`, `apps/aetherius-camera/package.json`, `apps/aetherius-campaigns/build.yaml`, `apps/aetherius-campaigns/package.json`, `apps/aetherius-canvas/build.yaml`, `apps/aetherius-canvas/package.json`, `apps/aetherius-clipboard/build.yaml`, `apps/aetherius-clipboard/package.json`, `apps/aetherius-clock/build.yaml`, `apps/aetherius-clock/package.json`, `apps/aetherius-cloud/build.yaml`, `apps/aetherius-cloud/package.json`, `apps/aetherius-commerce/build.yaml`, `apps/aetherius-commerce/package.json`, `apps/aetherius-community/build.yaml`, `apps/aetherius-community/package.json`, `apps/aetherius-companion/build.yaml`, `apps/aetherius-companion/package.json`, `apps/aetherius-compute-notebook/build.yaml`, `apps/aetherius-compute-notebook/package.json`, `apps/aetherius-compute/build.yaml`, `apps/aetherius-compute/package.json`, `apps/aetherius-contacts/build.yaml`, `apps/aetherius-contacts/package.json`, `apps/aetherius-course-author/build.yaml`, `apps/aetherius-course-author/package.json`, `apps/aetherius-crm/build.yaml`, `apps/aetherius-crm/package.json`, `apps/aetherius-crossplatform/build.yaml`, `apps/aetherius-crossplatform/package.json`, `apps/aetherius-data-flows/build.yaml`, `apps/aetherius-data-flows/package.json`, `apps/aetherius-database/build.yaml`, `apps/aetherius-database/package.json`, `apps/aetherius-design/build.yaml`, `apps/aetherius-design/package.json`, `apps/aetherius-desktop/build.yaml`, `apps/aetherius-desktop/package.json`, `apps/aetherius-devices/build.yaml`, `apps/aetherius-devices/package.json`, `apps/aetherius-diagnostics/build.yaml`, `apps/aetherius-diagnostics/package.json`, `apps/aetherius-diskUtility/build.yaml`, `apps/aetherius-diskUtility/package.json`, `apps/aetherius-documents/build.yaml`, `apps/aetherius-documents/package.json`, `apps/aetherius-drive/build.yaml`, `apps/aetherius-drive/package.json`, `apps/aetherius-earth-lab/build.yaml`, `apps/aetherius-earth-lab/package.json`, `apps/aetherius-editor/build.yaml`, `apps/aetherius-editor/package.json`, `apps/aetherius-energy/build.yaml`, `apps/aetherius-energy/package.json`, `apps/aetherius-engine/build.yaml`, `apps/aetherius-engine/package.json`, `apps/aetherius-engineering-studio/build.yaml`, `apps/aetherius-engineering-studio/package.json`, `apps/aetherius-engineering/build.yaml`, `apps/aetherius-engineering/package.json`, `apps/aetherius-events/build.yaml`, `apps/aetherius-events/package.json`, `apps/aetherius-family/build.yaml`, `apps/aetherius-family/package.json`, `apps/aetherius-files/build.yaml`, `apps/aetherius-files/package.json`, `apps/aetherius-finance/build.yaml`, `apps/aetherius-finance/package.json`, `apps/aetherius-focus/build.yaml`, `apps/aetherius-focus/package.json`, `apps/aetherius-food-wiki/build.yaml`, `apps/aetherius-food-wiki/package.json`, `apps/aetherius-football-card-game/build.yaml`, `apps/aetherius-football-card-game/package.json`, `apps/aetherius-forms/build.yaml`, `apps/aetherius-forms/package.json`, `apps/aetherius-games/build.yaml`, `apps/aetherius-games/package.json`, `apps/aetherius-guide/build.yaml`, `apps/aetherius-guide/package.json`, `apps/aetherius-health-library/build.yaml`, `apps/aetherius-health-library/package.json`, `apps/aetherius-health/build.yaml`, `apps/aetherius-health/package.json`, `apps/aetherius-ide/build.yaml`, `apps/aetherius-ide/package.json`, `apps/aetherius-industrial/build.yaml`, `apps/aetherius-industrial/package.json`, `apps/aetherius-innovation/build.yaml`, `apps/aetherius-innovation/package.json`, `apps/aetherius-input/build.yaml`, `apps/aetherius-input/package.json`, `apps/aetherius-jobs/build.yaml`, `apps/aetherius-jobs/package.json`, `apps/aetherius-knowledge/build.yaml`, `apps/aetherius-knowledge/package.json`, `apps/aetherius-language/build.yaml`, `apps/aetherius-language/package.json`, `apps/aetherius-layout/build.yaml`, `apps/aetherius-layout/package.json`, `apps/aetherius-learning/build.yaml`, `apps/aetherius-learning/package.json`, `apps/aetherius-ledgerlands/build.yaml`, `apps/aetherius-ledgerlands/package.json`, `apps/aetherius-legal/build.yaml`, `apps/aetherius-legal/package.json`, `apps/aetherius-mail/build.yaml`, `apps/aetherius-mail/package.json`, `apps/aetherius-maps/build.yaml`, `apps/aetherius-maps/package.json`, `apps/aetherius-mediaPlayer/build.yaml`, `apps/aetherius-mediaPlayer/package.json`, `apps/aetherius-medical-research/build.yaml`, `apps/aetherius-medical-research/package.json`, `apps/aetherius-meet/build.yaml`, `apps/aetherius-meet/package.json`, `apps/aetherius-messages/build.yaml`, `apps/aetherius-messages/package.json`, `apps/aetherius-ml-ops/build.yaml`, `apps/aetherius-ml-ops/package.json`, `apps/aetherius-model-lab/build.yaml`, `apps/aetherius-model-lab/package.json`, `apps/aetherius-monitor/build.yaml`, `apps/aetherius-monitor/package.json`, `apps/aetherius-music/build.yaml`, `apps/aetherius-music/package.json`, `apps/aetherius-nearby/build.yaml`, `apps/aetherius-nearby/package.json`, `apps/aetherius-network/build.yaml`, `apps/aetherius-network/package.json`, `apps/aetherius-news/build.yaml`, `apps/aetherius-news/package.json`, `apps/aetherius-node-graph/build.yaml`, `apps/aetherius-node-graph/package.json`, `apps/aetherius-notes/build.yaml`, `apps/aetherius-notes/package.json`, `apps/aetherius-operations/build.yaml`, `apps/aetherius-operations/package.json`, `apps/aetherius-pdf/build.yaml`, `apps/aetherius-pdf/package.json`, `apps/aetherius-people/build.yaml`, `apps/aetherius-people/package.json`, `apps/aetherius-photos/build.yaml`, `apps/aetherius-photos/package.json`, `apps/aetherius-pipelines/build.yaml`, `apps/aetherius-pipelines/package.json`, `apps/aetherius-preview/build.yaml`, `apps/aetherius-preview/package.json`, `apps/aetherius-print/build.yaml`, `apps/aetherius-print/package.json`, `apps/aetherius-property/build.yaml`, `apps/aetherius-property/package.json`, `apps/aetherius-reader/build.yaml`, `apps/aetherius-reader/package.json`, `apps/aetherius-recorder/build.yaml`, `apps/aetherius-recorder/package.json`, `apps/aetherius-reminders/build.yaml`, `apps/aetherius-reminders/package.json`, `apps/aetherius-remote/build.yaml`, `apps/aetherius-remote/package.json`, `apps/aetherius-renderer/build.yaml`, `apps/aetherius-renderer/package.json`, `apps/aetherius-research/build.yaml`, `apps/aetherius-research/package.json`, `apps/aetherius-safety/build.yaml`, `apps/aetherius-safety/package.json`, `apps/aetherius-scan/build.yaml`, `apps/aetherius-scan/package.json`, `apps/aetherius-scientific-visuals/build.yaml`, `apps/aetherius-scientific-visuals/package.json`, `apps/aetherius-screenshot/build.yaml`, `apps/aetherius-screenshot/package.json`, `apps/aetherius-search/build.yaml`, `apps/aetherius-search/package.json`, `apps/aetherius-security/build.yaml`, `apps/aetherius-security/package.json`, `apps/aetherius-service/build.yaml`, `apps/aetherius-service/package.json`, `apps/aetherius-settings/build.yaml`, `apps/aetherius-settings/package.json`, `apps/aetherius-sheets/build.yaml`, `apps/aetherius-sheets/package.json`, `apps/aetherius-slides/build.yaml`, `apps/aetherius-slides/package.json`, `apps/aetherius-source/build.yaml`, `apps/aetherius-source/package.json`, `apps/aetherius-spatial/build.yaml`, `apps/aetherius-spatial/package.json`, `apps/aetherius-store/build.yaml`, `apps/aetherius-store/package.json`, `apps/aetherius-sync/build.yaml`, `apps/aetherius-sync/package.json`, `apps/aetherius-taskManager/build.yaml`, `apps/aetherius-taskManager/package.json`, `apps/aetherius-tasks/build.yaml`, `apps/aetherius-tasks/package.json`, `apps/aetherius-terminal/build.yaml`, `apps/aetherius-terminal/package.json`, `apps/aetherius-textEditor/build.yaml`, `apps/aetherius-textEditor/package.json`, `apps/aetherius-travel/build.yaml`, `apps/aetherius-travel/package.json`, `apps/aetherius-updates/build.yaml`, `apps/aetherius-updates/package.json`, `apps/aetherius-vault/build.yaml`, `apps/aetherius-vault/package.json` … (complete list in FULL_FILE_INDEX.md)

### Plugins / extensions / adapters / connectors / skills / providers (301)

`.agents/aetherius.md`, `.githooks/pre-commit`, `.opencode/plugins/graphify.js`, `.opencode/skills/graphify/.graphify_version`, `.opencode/skills/graphify/SKILL.md`, `.opencode/skills/graphify/references/add-watch.md`, `.opencode/skills/graphify/references/exports.md`, `.opencode/skills/graphify/references/extraction-spec.md`, `.opencode/skills/graphify/references/github-and-merge.md`, `.opencode/skills/graphify/references/hooks.md`, `.opencode/skills/graphify/references/query.md`, `.opencode/skills/graphify/references/transcribe.md`, `.opencode/skills/graphify/references/update.md`, `AGENTS.md`, `apps/LedgerLands/AGENT.md`, `apps/LedgerLands/packages/auth/src/providers.ts`, `apps/LedgerLands/packages/marketplace/src/extensions.ts`, `apps/LedgerLands/packages/marketplace/test/extensions.test.ts`, `apps/aetherius-app-suite/src/cross-platform-adapters.ts`, `apps/aetherius-app-suite/src/format-adapter.ts`, `apps/aetherius-cloud/src/providers.ts`, `apps/aetherius-cloud/tests/providers.test.ts`, `apps/aetherius-engineering-studio/src/studio/studio-provider.tsx`, `apps/football-card-game/src/components/SkillBreakdown.tsx`, `apps/football-card-game/src/hooks/useQuantumResearch.ts`, `apps/football-card-game/src/hooks/useThreeDRenderer.ts`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-I-THE-FOUNDATIONS/PART-2-CHEMISTRY-OF-DRUGS/chapter-12-cutting-agents.md`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-II-THE-PLAYERS/PART-11-CORRUPT-PLAYERS/chapter-92-corrupt-border-agent.md`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-II-THE-PLAYERS/PART-7-ENFORCERS-REGULATORS/chapter-57-border-control-agent.md`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-II-THE-PLAYERS/PART-7-ENFORCERS-REGULATORS/chapter-59-dea-agent.md`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-II-THE-PLAYERS/PART-9-FINANCIAL-ENABLERS/chapter-72-real-estate-agent.md`, `books/Architecture of Shadows Book/MASTER-EDITION/VOLUME-III-THE-PROCESSES/PART-14-WEIGHT-MEASUREMENT/chapter-122-cutting-agent-detection.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-I-THE-FOUNDATIONS/PART-2-CHEMISTRY-OF-DRUGS/chapter-12-cutting-agents.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-II-THE-PLAYERS/PART-11-CORRUPT-PLAYERS/chapter-92-corrupt-border-agent.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-II-THE-PLAYERS/PART-7-ENFORCERS-REGULATORS/chapter-57-border-control-agent.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-II-THE-PLAYERS/PART-7-ENFORCERS-REGULATORS/chapter-59-dea-agent.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-II-THE-PLAYERS/PART-9-FINANCIAL-ENABLERS/chapter-72-real-estate-agent.md`, `books/Architecture of Shadows Book/STUDENT-EDITION/VOLUME-III-THE-PROCESSES/PART-14-WEIGHT-MEASUREMENT/chapter-122-cutting-agent-detection.md`, `components/ProviderStatus.tsx`, `docs/AGENT-COMMUNICATION-BRIDGE.md`, `docs/AGENT-MCP-REGISTRATION.md`, `docs/AGENT_TEAMS_AND_SPECIALISTS.md`, `docs/adr/ADR-004-AI-PROVIDERS-LOCAL-FIRST.md`, `docs/audit/OS-REGISTRY-EXTENSION.md`, `docs/audit/PLATFORM-REGISTRY-EXTENSION.md`, `docs/capabilities/CAP-agent-bridge.md`, `docs/evidence/agent-bridge-ci-failure-classification.yaml`, `docs/omniagent-reference-index.md`, `docs/omniagent-reference.provenance.test.ts`, `docs/project-fork-intake/Agent-Bridge/UPSTREAM-PROVENANCE.json`, `docs/project-fork-intake/Pi-Agent/UPSTREAM-PROVENANCE.json`, `docs/provider-fabric.md`, `docs/skill-discovery.md`, `docs/skill-packages.md`, `legacy-imports/Aetherial/03 folder/ComponentAdapter.js`, `legacy-imports/Aetherial/03 folder/skills-assessment.txt`, `legacy-imports/Aetherial/04 folder/AIBusinessAgent.ts`, `legacy-imports/Aetherial/04 folder/ComponentAdapter.js`, `legacy-imports/Aetherial/04 folder/ComponentAdapter_1.js`, `legacy-imports/Aetherial/04 folder/skills-assessment.txt`, `legacy-imports/Aetherial/05 folder/AIBusinessAgent.ts`, `legacy-imports/Aetherial/05 folder/AIBusinessAgent.tsx`, `legacy-imports/Aetherial/05 folder/AIBusinessAgent_1.ts`, `legacy-imports/Aetherial/05 folder/AIBusinessAgent_2.ts`, `legacy-imports/Aetherial/06 folder/AIBusinessAgent.ts`, `legacy-imports/Aetherial/06 folder/AIBusinessAgent.tsx`, `legacy-imports/Aetherial/06 folder/AIBusinessAgent_1.ts`, `legacy-imports/Aetherial/06 folder/AIBusinessAgent_2.ts`, `legacy-imports/Aetherial/06 folder/module-wireframes.md`, `legacy-imports/Aetherial/07 folder/AIBusinessAgent.ts`, `legacy-imports/Aetherial/07 folder/AIBusinessAgent_1.ts`, `legacy-imports/Aetherial/07 folder/EducationModule.tsx`, `legacy-imports/Aetherial/07 folder/EnhancedJobsModule.tsx`, `legacy-imports/Aetherial/07 folder/JobsModule.tsx`, `legacy-imports/Aetherial/07 folder/MarketplaceModule.tsx`, `legacy-imports/Aetherial/07 folder/SocialModule.tsx`, `legacy-imports/Aetherial/07 folder/module-wireframes.md`, `legacy-imports/Aetherial/08 folder/EducationModule.tsx`, `legacy-imports/Aetherial/08 folder/EducationModule_1.tsx`, `legacy-imports/Aetherial/08 folder/EnhancedJobsModule.tsx`, `legacy-imports/Aetherial/08 folder/JobsModule.tsx`, `legacy-imports/Aetherial/08 folder/MarketplaceModule.tsx`, `legacy-imports/Aetherial/08 folder/SocialModule.tsx`, `legacy-imports/Aetherial/08 folder/iot_manufacturing_module.py`, `legacy-imports/Aetherial/08 folder/metaverse_module.py`, `legacy-imports/Aetherial/09 folder/iot_manufacturing_module.py`, `legacy-imports/Aetherial/09 folder/metaverse_module.py`, `legacy-imports/Aetherial/09 folder/metaverse_module_1.py`, `legacy-imports/Aetherial/12 folder/ComponentAdapter.js`, `legacy-imports/Aetherial/Other/ai-agent-config.py`, `legacy-imports/Aetherial/Other/dynamic-agent-manager (1).py`, `legacy-imports/Aetherial/Other/dynamic-agent-manager.py`, `legacy-imports/Niche_platform/docs/skills-assessment.txt`, `legacy-imports/Niche_platform/src/app/api/social/socialModule.ts`, `legacy-imports/Niche_platform/src/app/providers.tsx`, `legacy-imports/Niche_platform/src/components/social/socialModule.ts`, `legacy-imports/Niche_platform/src/components/ui/NotificationContextProvider.tsx`, `legacy-imports/Niche_platform/src/components/ui/ToastProvider.tsx`, `legacy-imports/Niche_platform/src/utils/ComponentAdapter.js`, `legacy-imports/Niche_platform/test/components/social/socialModule.test.ts`, `legacy-imports/Niche_platform/test/utils/mock-hooks.tsx`, `legacy-imports/Niche_platform/test/utils/test-providers.tsx`, `legacy-imports/Quantum-OS/icons/plugin.svg`, `legacy-imports/Veyra/apps/web/middleware.ts`, `legacy-imports/Veyra/services/agents/README.md`, `legacy-imports/Veyra/services/api-gateway/app/agent_command_center.py`, `legacy-imports/Veyra/services/api-gateway/app/ai/autonomous_agent.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_agents/__init__.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_agents/portfolio_agents.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_agents/trading_agents.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_employees/agent_config.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_employees/financial_agents.py`, `legacy-imports/Veyra/services/api-gateway/app/ai_employees/multi_agent_manager.py`, `legacy-imports/Veyra/services/api-gateway/app/analytics/powerbi_connector.py`, `legacy-imports/Veyra/services/api-gateway/app/api_auth_middleware.py`, `legacy-imports/Veyra/services/api-gateway/app/autonomous_agent_framework.py`, `legacy-imports/Veyra/services/api-gateway/app/brokers/fix_connector.py`, `legacy-imports/Veyra/services/api-gateway/app/data_providers/__init__.py`, `legacy-imports/Veyra/services/api-gateway/app/data_providers/polygon_provider.py`, `legacy-imports/Veyra/services/api-gateway/app/defi/dex_connectors.py`, `legacy-imports/Veyra/services/api-gateway/app/esg/providers.py`, `legacy-imports/Veyra/services/api-gateway/app/middleware/error_handler.py`, `legacy-imports/Veyra/services/api-gateway/app/middleware/rate_limiting.py`, `legacy-imports/Veyra/services/api-gateway/app/multi_agent_ai_architecture.py`, `legacy-imports/Veyra/services/api-gateway/app/trading/freqtrade_adapter.py`, `legacy-imports/Veyra/services/api-gateway/app/trading/webhook_bridge.py`, `legacy-imports/Veyra/services/api-gateway/app/webhooks/notification_system.py`, `legacy-imports/Veyra/services/api-gateway/app/webhooks/webhook_system.py`, `legacy-imports/Veyra/tests/integration/tests/comprehensive_module_test.py`, `legacy-imports/Veyra/tests/integration/tests/test_all_modules.py`, `legacy-imports/Veyra/tests/integration/tests/test_autonomous_agent_framework.py`, `legacy-imports/Veyra/tests/integration/tests/test_multi_agent_ai_architecture.py`, `legacy-imports/Veyra/tests/integration/tests/test_new_modules.py`, `legacy-imports/Veyra/tests/integration/tests/test_trading_module.py`, `legacy-imports/Veyra/tests/integration/tests/test_trading_modules.py`, `legacy-imports/Web-platform-with-E-commerce-E-learning-social-media-job-hunting-post-articles-blockchain-ai/skills-assessment.txt`, `legacy-imports/aetherial-platform/.windsurf-hook.sh`, `legacy-imports/aetherial-platform/client/src/_core/hooks/useAuth.ts`, `legacy-imports/aetherial-platform/client/src/components/ToastProvider.tsx`, `legacy-imports/aetherial-platform/client/src/components/imported/other/AIBusinessAgent.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/EducationModule.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/EducationModule_1.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/EnhancedJobsModule.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/JobsModule.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/MarketplaceModule.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/components/imported/other/SocialModule.tsx.unavailable`, `legacy-imports/aetherial-platform/client/src/hooks/useAccessibility.tsx`, `legacy-imports/aetherial-platform/client/src/hooks/useComposition.ts`, `legacy-imports/aetherial-platform/client/src/hooks/useKeyboardShortcuts.ts`, `legacy-imports/aetherial-platform/client/src/hooks/useMobile.tsx`, `legacy-imports/aetherial-platform/client/src/hooks/usePersistFn.ts`, `legacy-imports/aetherial-platform/client/src/hooks/useWebSocket.ts`, `legacy-imports/aetherial-platform/client/src/lib/hooks/useApi.ts`, `legacy-imports/aetherial-platform/client/src/pages/AIAgents.tsx`, `legacy-imports/aetherial-platform/docs/src/components/HomepageFeatures/styles.module.css`, `legacy-imports/aetherial-platform/docs/src/pages/index.module.css`, `legacy-imports/aetherial-platform/server/_core/middleware/rate-limit.ts`, `legacy-imports/aetherial-platform/server/_core/middleware/request-logger.ts`, `legacy-imports/aetherial-platform/server/_core/middleware/security.ts`, `legacy-imports/aetherial-platform/server/_core/middleware/validation.ts`, `legacy-imports/aetherial-platform/server/auth/src/middleware/auth.middleware.ts`, `legacy-imports/aetherial-platform/server/auth/src/middleware/validation.middleware.ts`, `legacy-imports/aetherial-platform/server/auth/src/utils/oauth-providers.ts`, `legacy-imports/aetherial-platform/server/integration/platform-connector.ts`, `legacy-imports/aetherial-platform/server/middleware/admin.ts`, `legacy-imports/aetherial-platform/server/middleware/auth.ts`, `legacy-imports/aetherial-platform/server/middleware/performance.ts`, `legacy-imports/aetherial-platform/server/middleware/rateLimit.ts`, `legacy-imports/aetherial-platform/server/middleware/rbac.ts`, `legacy-imports/aetherial-platform/tests/auth/middleware/auth.middleware.spec.ts`, `legacy-imports/aetherium/aetherium/ai-systems/backend/plugins.py`, `legacy-imports/aetherium/aetherium/ai-systems/frontend/PluginChainBuilder.jsx`, `legacy-imports/aetherium/aetherium/ai-systems/frontend/PluginGraphBuilder.jsx`, `legacy-imports/aetherium/aetherium/ai-systems/frontend/PluginMarketplace.jsx`, `legacy-imports/aetherium/aetherium/ai-systems/modules/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/ai/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/ai/app.py`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/auth/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/auth/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/blockchain/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/blockchain/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/crm/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/crm/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/finance/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/finance/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/hr/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/hr/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/scm/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/backend/scm/app.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/contracts/HelloWorld.sol`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/contracts/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/docs/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/docs/architecture.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/frontend/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/frontend/pages/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/frontend/pages/index.tsx`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/infra/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/infra/docker-compose.yml`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/mobile/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/mobile/lib/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/mobile/lib/main.dart`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/shared/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/shared/types.d.ts`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/smart_devices/README.device.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/smart_devices/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/tests/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/src/ai/improvements_module.md`, `legacy-imports/aetherium/aetherium/ai-systems/systems/src/ai/improvements_module.py`, `legacy-imports/aetherium/aetherium/ai-systems/systems/src/mock_modules/README.md`, `legacy-imports/aetherium/aetherium/ai-systems/systems/src/mock_modules/init.py`, `legacy-imports/aetherium/aetherium/ai-systems/systems/src/mock_modules/tensorflow.py`, `legacy-imports/aetherium/aetherium/ai-systems/systems/src/multidisciplinary_ai/cosmology/cosmology_module.py`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/advanced_modules/advanced_engineering_ai.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/advanced_modules/advanced_engineering_ai_improvements.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/advanced_modules/neuromorphic_computing.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/advanced_modules/readme.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai/accelerators/time_crystal_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai/audio/audio_module_api.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai/audio/audio_module_architecture.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai/audio/audio_module_examples.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai/improvements_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/ai_agents.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/applications/api/backend/src/agents/README.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/applications/api/backend/src/agents/codegen_agent.py`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/applications/api/backend/src/agents/custom_agent.py`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/animal_environmental_protection_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/experiential_learning_emotional_memory_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/human_genetics_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/non_violence_and_peaceful_resolution_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/rife_healing_frequencies_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/concepts/universal_life_communication_and_improvement_module.md`, `legacy-imports/aetherium/aetherium/resources/knowledge-base/documentation/system requirement docs/src/ai/improvements_module.py`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/README.md`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/applypatch_msg.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/commit_msg.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/fsmonitor_watchman.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/post_update.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_applypatch.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_commit.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_merge_commit.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_push.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_rebase.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/pre_receive.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/prepare_commit_msg.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/push_to_checkout.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/sendemail_validate.sample`, `legacy-imports/aetherium/archive/obsolete_directories/git/hooks/update.sample`, `legacy-imports/aetherium/src/agents/multi_agent_orchestrator.py`, `legacy-imports/aetherium/src/hooks/useAetherium.ts`, `legacy-imports/aetherium/src/services/advanced_tools_extension.py`, `legacy-imports/aetherium/src/services/advanced_tools_extension_2.py`, `migrations/consolidated/football-card-game/src/components/SkillBreakdown.tsx`, `migrations/consolidated/football-card-game/src/hooks/useQuantumResearch.ts`, `migrations/consolidated/football-card-game/src/hooks/useThreeDRenderer.ts`, `migrations/consolidated/ledgerlands/AGENT.md`, `migrations/consolidated/ledgerlands/packages/auth/src/providers.ts`, `migrations/consolidated/ledgerlands/packages/marketplace/src/extensions.ts`, `migrations/consolidated/ledgerlands/packages/marketplace/test/extensions.test.ts`, `migrations/retirement/backups/Pi-Agent-git-mirror.tar.gz`, `native/aether-boot-logic/src/plugins.rs`, `native/aether-boot-logic/src/provider.rs`, `notebooks/free-gpu/agent-worker.ipynb`, `orchestration/agents.manifest.json`, `orchestration/model-router/providers-paid.json`, `orchestration/model-router/providers.json`, `predecessors/aetherius-os-worldclass-prototype/aetherius/docs/ADAPTER.md`, `src/ai/provider.ts`, `src/providers/agentBridge.ts`, `src/providers/benchmarks.ts`, `src/providers/capabilities.test.ts`, `src/providers/capabilities.ts`, `src/providers/catalog.ts`, `src/providers/compute.ts`, `src/providers/gemini.test.ts`, `src/providers/gemini.ts`, `src/providers/genesis.ts`, `src/providers/groq.test.ts`, `src/providers/groq.ts` … (complete list in FULL_FILE_INDEX.md)

### Workflows / deployment (92)

`.github/workflows/absorb-apps-and-book.yml`, `.github/workflows/add-athena-athletics-app.yml`, `.github/workflows/add-project-app-slices.yml`, `.github/workflows/apps.yml`, `.github/workflows/ci.yml`, `.github/workflows/consolidation-validation.yml`, `.github/workflows/cross-platform-qualification.yml`, `.github/workflows/fork-provenance-ingest.yml`, `.github/workflows/legacy-absorption-import.yml`, `.github/workflows/map-and-test-estate.yml`, `.github/workflows/native-kernel-boot.yml`, `.github/workflows/pages.yml`, `.github/workflows/release-desktop.yml`, `apps/LedgerLands/.github/workflows/ci.yml`, `apps/LedgerLands/apps/api/Dockerfile`, `apps/LedgerLands/apps/web/Dockerfile`, `apps/LedgerLands/docker-compose.yml`, `deploy/selfhost/docker-compose.yml`, `docs/absorbed/QVA-merged/Dockerfile`, `docs/absorbed/QVA-merged/docker-compose.yml`, `docs/absorbed/self-building-ai/devcontainer/docker-compose.yml`, `legacy-imports/QVA-merged/Dockerfile`, `legacy-imports/QVA-merged/docker-compose.yml`, `legacy-imports/Veyra/.github/workflows/ci-cd-enterprise.yml`, `legacy-imports/Veyra/.github/workflows/ci-cd.yml`, `legacy-imports/Veyra/.github/workflows/ci.yml`, `legacy-imports/Veyra/.github/workflows/ci_simple.yml`, `legacy-imports/Veyra/.github/workflows/cron.yml`, `legacy-imports/Veyra/.github/workflows/deploy-aws.yml`, `legacy-imports/Veyra/.github/workflows/deploy-azure.yml`, `legacy-imports/Veyra/.github/workflows/deploy-cloudflare.yml`, `legacy-imports/Veyra/.github/workflows/deploy-gcp.yml`, `legacy-imports/Veyra/.github/workflows/deploy.yml`, `legacy-imports/Veyra/.github/workflows/neon_workflow.yml`, `legacy-imports/Veyra/.github/workflows/secret-scan.yml`, `legacy-imports/Veyra/.windsurf/workflows/security.md`, `legacy-imports/Veyra/docker/Dockerfile`, `legacy-imports/Veyra/infrastructure/docker/docker/Dockerfile`, `legacy-imports/Veyra/packages/config/Dockerfile`, `legacy-imports/Veyra/packages/config/docker-compose.yml`, `legacy-imports/Veyra/packages/config/docker/Dockerfile`, `legacy-imports/Veyra/services/api-gateway/Dockerfile`, `legacy-imports/aetherial-platform/.github/workflows/ci-cd.yml`, `legacy-imports/aetherial-platform/.github/workflows/deploy-docs.yml`, `legacy-imports/aetherial-platform/Dockerfile`, `legacy-imports/aetherial-platform/docker-compose.yml`, `legacy-imports/aetherial-platform/server/ai/1_core_infrastructure/docker-compose.yml`, `legacy-imports/aetherium/.github/workflows/README.md`, `legacy-imports/aetherium/.github/workflows/ci.yml`, `legacy-imports/aetherium/aetherium/Dockerfile`, `legacy-imports/aetherium/aetherium/ai-systems/modules/erp/infra/docker-compose.yml`, `legacy-imports/aetherium/aetherium/operations/knowledge-base/cicd/github/workflows/README.md`, `legacy-imports/aetherium/aetherium/operations/knowledge-base/cicd/github/workflows/auto_update_all.yml`, `legacy-imports/aetherium/aetherium/operations/knowledge-base/cicd/github/workflows/ci_cd.yml`, `legacy-imports/aetherium/aetherium/operations/knowledge-base/cicd/github/workflows/docs_check.yml`, `legacy-imports/aetherium/aetherium/operations/knowledge-base/cicd/github/workflows/sync_plan.yml`, `legacy-imports/aetherium/aetherium/platform/docker-compose.yml`, `legacy-imports/aetherium/config/docker-compose.yml`, `legacy-imports/self-building-ai/devcontainer/docker-compose.yml`, `migrations/consolidated/ledgerlands/.github/workflows/ci.yml`, `migrations/consolidated/ledgerlands/apps/api/Dockerfile`, `migrations/consolidated/ledgerlands/apps/web/Dockerfile`, `migrations/consolidated/ledgerlands/docker-compose.yml`, `packaging/vm/Dockerfile`, `packaging/vm/docker-compose.yml`, `src/workflows/bridgeAction.test.ts`, `src/workflows/bridgeAction.ts`, `src/workflows/deliverable.test.ts`, `src/workflows/deliverable.ts`, `src/workflows/directives.test.ts`, `src/workflows/directives.ts`, `src/workflows/disclosure.test.ts`, `src/workflows/disclosure.ts`, `src/workflows/discovery.test.ts`, `src/workflows/discovery.ts`, `src/workflows/evidenceGate.test.ts`, `src/workflows/evidenceGate.ts`, `src/workflows/executors.ts`, `src/workflows/index.ts`, `src/workflows/lifecycle.ts`, `src/workflows/modelInvoke.test.ts`, `src/workflows/modelInvoke.ts`, `src/workflows/packages.test.ts`, `src/workflows/packages.ts`, `src/workflows/promotion.test.ts`, `src/workflows/promotion.ts`, `src/workflows/routines.ts`, `src/workflows/runtime.ts`, `src/workflows/skills.ts`, `src/workflows/types.ts`, `src/workflows/validate.ts`, `src/workflows/workflows.test.ts`

### Complete top-level folder inventory (38 roots)

`legacy-imports` (6782), `apps` (1439), `books` (798), `docs` (550), `migrations` (465), `src` (259), `components` (202), `research` (193), `tools` (98), `native` (68), `tests` (68), `(root files)` (42), `orchestration` (28), `scripts` (26), `kernel` (23), `.github` (13), `src-tauri` (13), `.opencode` (11), `predecessors` (11), `registry` (10), `release` (10), `acceptance` (9), `packaging` (7), `deploy` (6), `public` (6), `frontend` (4), `notebooks` (3), `services` (3), `LICENSES` (2), `api` (2), `cloud` (2), `genesis` (2), `.acceptance-state` (1), `.agents` (1), `.githooks` (1), `lab` (1), `models` (1), `utils` (1)


## Aetherius_One

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | sha() |
| `extensions/aetherius_app.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/harness_bridge.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/mission.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/receipts.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/repo_batch.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/repo_sync.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/research_tool.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/subagents.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 3 | function |
| `harness/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `harness/agent_bridge.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `harness/agent_bridge_integration.py` | 1 | 4 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | IntegrationError, SkillClearanceError, SkillClearance, AuthoritativeToolExecutor |
| `harness/agent_bridge_tools.py` | 1 | 2 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | ToolBridgeError, EngineeringToolBridge |
| `harness/agent_runtime.py` | 1 | 4 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | AgentRuntimeError, GuardrailError, MessageBus, AgentRuntime, check_guardrails(), evaluate_runtime() |
| `harness/approvals.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | ApprovalError, Approvals |
| `harness/assess.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), redact(), _safe_files(), tree_digest(), assess(), to_markdown(), write_report() |
| `harness/audit_chain.py` | 1 | 2 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | AuditChainError, AuditChain, _now(), _canonical(), _digest() |
| `harness/auto_delivery.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | generate_from_crosswalk() |
| `harness/benchmark.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _read(), _score_dimension(), evaluate(), render_markdown() |
| `harness/bounded_delivery.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), select_next(), run_package() |
| `harness/budgets.py` | 1 | 2 | 2 | 29 | 0 | 0 | 0 | 0 | 1 | BudgetError, BudgetService, _now(), default_budget() |
| `harness/changes.py` | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | ChangeError, _now(), _sha_bytes(), _sha_file(), _canonical(), proposal_digest(), _snapshot_map(), build_change_proposal(), write_change_proposal(), write_completion_report(), verify_change_proposal(), _publication_resource(), request_publication_approval(), authorise_publication(), publish_change_proposal() |
| `harness/cli.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | main() |
| `harness/compute_reference.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | decode_binary(), encode_binary(), decode(), encode(), ternary_logic(), execute() |
| `harness/continuous_controller.py` | 1 | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | ContinuousController |
| `harness/craft.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _criteria(), plan_from_spec() |
| `harness/cross_repo_programme.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | _hash_ok(), _registry_paths(), load_authorized_repositories(), load_authoritative_requirement_ids(), _safe_rel_path(), _verify_remote(), _verify_artifacts(), _verify_ci(), _verify_dependencies(), _verify_stage_evidence(), validate_publication_report() |
| `harness/crosswalk.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _rec(), merge(), verify() |
| `harness/dashboard.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | _count_ids(), registry_stats(), task_stats(), workflow_view(), worker_view(), snapshot(), _run_gates(), project_view(), render_html(), generate() |
| `harness/datamanifest.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | validate_manifest(), validate_all(), score_gate() |
| `harness/decision.py` | 1 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | DecisionError, _get(), _check(), evaluate(), run(), _score_rules(), evaluate_laya() |
| `harness/demo_project.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _write(), make_demo_project(), make_expenses_project() |
| `harness/engineering_tools.py` | 1 | 3 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | TrustedTestPolicy, ToolError, WorkspaceTools, _sha256_file(), run_unittest_inprocess() |
| `harness/evalharness.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | bits_per_byte(), perplexity(), accuracy(), gated_benchmark(), heldout_report() |
| `harness/evidence.py` | 1 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | EvidenceError, EvidenceBindingError, _now(), sha256_file(), _norm_hash(), make_record(), verify_record(), verify_manifest(), verify_completion() |
| `harness/evidence_paths.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | confined_file(), _python_declarations(), implementation_reference_valid(), test_reference_valid() |
| `harness/execution_adapters.py` | 1 | 3 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | ExecutorBlocked, PiHostExecutor, IndependentVerifier |
| `harness/github_publication_resolver.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 1 | GitHubResolutionError, GitHubResolver |
| `harness/hive_mind_orchestrator.py` | 1 | 6 | 8 | 40 | 0 | 0 | 0 | 0 | 1 | OrchestrationError, PermissionDenied, BudgetExceeded, OrchestratorRegistry, AgentSession, UniversalHiveMind, _now(), _nonneg_int(), _nonempty_str(), _string_set(), _sha256_text(), register_orchestrator(), select_orchestrator(), _empty_state() |
| `harness/hive_mind_rea.py` | 1 | 13 | 1 | 23 | 0 | 0 | 0 | 0 | 0 | HiveREAError, ProviderModel, PreflightGate, ActivityLedger, Fact, Blackboard, Lease, WorktreeLeaseRegistry, Role, TeamAssembler, Task, TaskGraph, UniversalHiveREA, provider_fallback_chain() |
| `harness/ide.py` | 1 | 1 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | IDEView, _is_private(), _contains_sensitive() |
| `harness/identity.py` | 1 | 2 | 9 | 17 | 0 | 0 | 0 | 0 | 0 | IdentityError, IdentityStore, _inv(), _add(), _mul(), _on_curve(), canonical(), action_digest(), public_key_xy(), _der_sig(), verify_signature() |
| `harness/iface.py` | 1 | 1 | 86 | 0 | 0 | 0 | 0 | 0 | 2 | InterfaceError, capabilities(), _approved(), _ctx(), dispatch(), _describe(), _proj_reg(), _op_proj_seed(), _op_proj_register(), _op_proj_list(), _op_proj_get(), _op_proj_select(), _op_proj_selected(), _op_task_create(), _op_task_start(), _op_proj_search(), _op_proj_update(), _op_proj_export(), _op_proj_import(), _op_assess() … |
| `harness/integration_tests` | 1 | 1 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | TestGeneratedRequirementPackageArtifacts, strict_integration_enabled() |
| `harness/jarvis.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | parse(), handle(), cli() |
| `harness/kbindex.py` | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | KBError, _connect(), _title(), build(), search(), stats() |
| `harness/live.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _default_fetch(), collect() |
| `harness/llm.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | LLMError, authorised_go_models(), _opener(), chat(), route_and_call() |
| `harness/lowbit.py` | 1 | 2 | 15 | 3 | 0 | 0 | 0 | 0 | 0 | RouteDecision, PrecisionRouter, _mask(), popcount(), pack_bits(), unpack_bits(), pack_binary_signs(), _bad_sign(), unpack_binary_signs(), pack_ternary(), unpack_ternary(), binary_dot(), binary_gemv(), ternary_dot(), ternary_gemv(), quantize_binary_row(), quantize_ternary_row() |
| `harness/mcp.py` | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | MCPError, validate_message(), tool_descriptors_from_mcp(), build_plugin_manifest(), validate_tool_call(), capabilities() |
| `harness/mcp_client.py` | 1 | 2 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | MCPClientError, MCPHttpClient, _redact() |
| `harness/memory.py` | 1 | 2 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | MemoryError, MemoryStore, embed_text(), cosine() |
| `harness/observability.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | ObservabilityError, Tracer |
| `harness/openrouter.py` | 1 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | OpenRouterError, build_request(), urllib_post(), parse_response(), call_with_gate() |
| `harness/pagination.py` | 1 | 2 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | PaginationError, Paginator, _default_key() |
| `harness/pce_adapter.py` | 1 | 2 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | PCEAdapterError, PCEAdapter |
| `harness/planner.py` | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | PlanError, _priority(), plan() |
| `harness/platform_capabilities.py` | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | _probe_filesystem(), _probe_socket(), _probe_subprocess(), _default_probes(), validate_worker_proof(), discover_capabilities(), route_execution(), dispatch_route() |
| `harness/plugins.py` | 1 | 2 | 4 | 6 | 0 | 0 | 0 | 0 | 0 | PluginError, PluginRegistry, _now(), _canonical(), validate_manifest(), capabilities() |
| `harness/policy.py` | 1 | 4 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | PolicyError, PolicyDenied, PolicyPathError, Policy |
| `harness/programme_completion.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | canonical_ids(), _mapped_valid(), _trusted_reviewers(), _revoked(), _revocation_key(), _independent_valid(), evaluate_programme_completion() |
| `harness/programme_control.py` | 1 | 6 | 5 | 25 | 0 | 0 | 0 | 0 | 0 | ProgrammeControlError, LeaseConflict, RevisionConflict, TaskExists, _FileLock, ProgrammeControlStore, _path_thread_lock(), _now(), _canonical(), _digest(), _atomic_write() |
| `harness/project_engine.py` | 1 | 2 | 6 | 10 | 0 | 0 | 0 | 0 | 0 | MockProvider, CompletionEngine, _sha256_bytes(), _sha256_file(), snapshot_digest(), run_tests_inprocess(), _approved_fixture_digest(), _rd() |
| `harness/projects.py` | 1 | 4 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | RegistryError, DuplicateProject, StaleStateError, ProjectRegistry, _now() |
| `harness/provider_gate.py` | 1 | 2 | 5 | 16 | 0 | 0 | 0 | 0 | 0 | ProviderGateError, ProviderGate, payload_digest(), _validate_request_options(), reservation_estimate(), _default_requests(), _history() |
| `harness/provider_policy_bridge.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | BridgeError, ProviderPolicyBridge |
| `harness/provider_stream.py` | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | ProviderStreamError, run_gated_stream() |
| `harness/providers.py` | 1 | 2 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | ProviderError, ProviderRegistry, is_zero_cost() |
| `harness/publication_integrity.py` | 1 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | 0 | _root_real(), _contained_no_symlink(), verify_runtime_outside_source(), parse_manifest(), _read_manifest(), _check_required(), verify_local_manifest(), _git_dir(), parse_git_index(), _read_index(), _git_blob_sha(), verify_git_index(), _read_loose_object(), _resolve_commit(), _tree_lookup(), verify_git_commit(), verify_staged_and_committed() |
| `harness/publication_policy.py` | 1 | 2 | 5 | 2 | 0 | 0 | 0 | 0 | 0 | PublicationPolicyError, PublicationAuthority, policy_digest(), validate_publication(), _parse_ts(), _norm_time(), _canonical_digest() |
| `harness/queue.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | QueueError, DurableQueue |
| `harness/rea.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _first_readme(), inspect(), to_markdown(), write_spec() |
| `harness/requirement_package_validator.py` | 1 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | 0 | _root_real(), _resolve_safe(), _exists(), _size_ok(), _sha256(), _text(), _read_small_file(), _git_head(), _as_list(), _is_str_list(), _is_nonempty_str(), _ast_for(), _symbol_ok(), _test_ok(), _count_tests(), _normalize_criteria_row(), _normalize_criteria_registry(), _normalize_criteria_argument(), _load_authoritative_criteria(), _schema_payload() … |
| `harness/requirements_authority.py` | 1 | 2 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | AuthorityError, RequirementsAuthority |
| `harness/requirements_cli.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `harness/requirements_engine.py` | 1 | 2 | 3 | 34 | 0 | 0 | 0 | 0 | 0 | RequirementsEngineError, RequirementsEngine, _now(), _canon(), _digest() |
| `harness/requirements_runner.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | RunnerError, ProgrammeRunner |
| `harness/research.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _best_excerpt(), _slug(), run_research() |
| `harness/sandbox.py` | 1 | 2 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | SandboxError, ToolSandbox |
| `harness/schema.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | _yaml_ids(), validate_registries(), validate_json_object(), validate_repo(), validate_state(), main() |
| `harness/sdk.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | AetheriusSDK |
| `harness/search.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 1 | _default_opener(), brave_search(), robots_allowed() |
| `harness/skills.py` | 1 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | SkillError, _redact(), _excerpt(), _severity_order(), _empty_result(), scan_skill(), parse_frontmatter(), load_skill(), discover() |
| `harness/specification.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | parse_registry(), assess_completeness(), propose_elaboration() |
| `harness/standing_policy.py` | 1 | 2 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | PolicyError, StandingPolicy |
| `harness/storage.py` | 1 | 5 | 4 | 21 | 0 | 0 | 0 | 0 | 0 | StorageError, SchemaError, MigrationError, JsonExecutionStore, ExecutionCompatStore, sqlite_available(), _initial_doc(), _canonical(), _digest() |
| `harness/store.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | StoreError, StateLocked, JsonStore |
| `harness/streaming.py` | 1 | 2 | 2 | 3 | 0 | 0 | 0 | 0 | 0 | StreamError, BudgetedStream, parse_sse(), parse_jsonl() |
| `harness/tasks.py` | 1 | 5 | 3 | 29 | 0 | 0 | 0 | 0 | 0 | TaskError, EvidenceError, TransitionError, VerificationError, TaskBoard, _now(), sha256_file(), json_dump() |
| `harness/ternary.py` | 1 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | validate_digits(), int_to_balanced(), balanced_to_int(), _check_len(), canonical(), to_unbalanced(), int_to_unbalanced(), _int_to_unbalanced(), from_unbalanced(), add(), multiply(), add_unbalanced(), multiply_unbalanced(), negate() |
| `harness/test_evidence.py` | 1 | 2 | 6 | 14 | 0 | 0 | 0 | 0 | 0 | EvidenceValidationError, Collector, _git(), _sha256_file(), _flat(), collect(), validate(), main() |
| `harness/test_evidence_validate.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _isb(), _isint(), check_v31(), validate_doc(), main() |
| `harness/tests` | 81 | 155 | 36 | 730 | 0 | 0 | 0 | 0 | 2 | TestRound11, Base, TestA1Verification, TestA2Approvals, TestA3Pagination, TestD1DNSFailClosed, TestRequirementsEngine, TestReadinessAndCheckpoint, TestOpenRouterTransport, TestProviderGateEstimateRegression, T, TestPrimitives, TestBackupRestore, TestRound15, _pub(), _sign(), Round21Base, TestConcurrencyAndRaces, TestAtomicLifecycle, TestMigrationAndFailClosed … |
| `harness/tool_boundary.py` | 1 | 9 | 14 | 52 | 0 | 0 | 0 | 0 | 0 | ToolBoundaryError, ToolRegistrationError, ToolProtocolError, ToolPolicyDenied, ToolIsolationError, ToolExecutionError, ToolRegistry, MCPSession, ToolBoundary, _now(), _canonical(), _sha256_bytes(), digest_obj(), _contains_secret(), redact_text(), sanitize_value(), _validate_schema_definition(), validate_value(), unsanitised_manifest_secret(), validate_tool_manifest() … |
| `harness/validation.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), _tree(), validate_checkpoint() |
| `harness/vault.py` | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | VaultError, _rotl(), _quarter(), chacha20_block(), chacha20_xor(), poly1305(), _pad16(), _aead_tag(), aead_encrypt(), aead_decrypt(), derive_key(), collect(), create_backup(), restore_backup(), verify_archive() |
| `harness/web.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | SafeRedirect, strip_html(), host_blocked(), _open_with_checked_redirects(), fetch_text() |
| `harness/worker_adapters.py` | 1 | 4 | 7 | 19 | 0 | 0 | 0 | 0 | 0 | IsolatedWorkerAdapter, GitHubActionsAdapter, CrabboxAdapter, LocalContainerAdapter, _norm_digest(), _norm_git_blob(), proof_core_digest(), validate_isolation_proof(), _qualification_reasons(), adapter_capabilities(), adapter_for() |
| `harness/worker_isolation_probe.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 7 | _can_write(), check_filesystem(), check_cross_project(), check_credentials(), check_network(), check_resource_limits(), check_process_termination(), check_cleanup(), _arg(), build_proof(), main() |
| `harness/worker_qualification.py` | 1 | 8 | 8 | 35 | 0 | 0 | 0 | 0 | 0 | QualificationError, QualificationStateError, QualificationAuthorizationError, QualificationProofError, QualificationStore, QualificationController, QualificationContractError, GitHubActionsQualificationTransport, _now(), _canonical(), _digest(), _norm_digest(), validate_qualification_config(), prepare_push_qualification_request(), validate_publication_preflight(), validate_operational_dispatch() |
| `harness/workers.py` | 1 | 8 | 8 | 40 | 0 | 0 | 0 | 0 | 0 | WorkerError, WorkerDisabled, WorkerContractError, WorkerAuthorizationError, WorkerStateError, WorkerAccountingError, WorkerRegistry, AgentBridge, _now(), _canonical(), _digest(), build_job_spec(), spec_digest(), validate_job_spec(), dispatch_worker(), capabilities() |
| `harness/workflow.py` | 1 | 5 | 4 | 24 | 0 | 0 | 0 | 0 | 0 | WorkflowError, WorkflowStateError, WorkflowBlockedError, WorkflowStore, WorkflowEngine, _now(), _sync_workflow(), _run_locked(), run() |
| `harness/workspace.py` | 1 | 6 | 5 | 23 | 0 | 0 | 0 | 0 | 0 | WorkspaceError, WorkspaceDenied, IsolationUnavailable, Workspace, WorkspacePolicy, WorkspaceRegistry, is_protected(), ignore_protected(), _clean_rel(), capabilities(), require_isolated_worker() |
| `ide/invalid_ws_test.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `ide/references` | 32 | 0 | 0 | 0 | 85 | 2 | 43 | 0 | 1 | defineConfig, App, ViewMode, ThemeType, SurfaceTab, RightSurfaceTab, CommitItem, GitFileChange, PlanStep, CodeChip, ChatMessage, ProjectSession, FileItem, TaskItem, TeamAgent, TerminalLine, KeybindingCategory, KeybindingItem, TerminalPaletteId, TerminalPalette … |
| `ide/valid_ws_test.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `ide/workspace` | 85 | 24 | 26 | 94 | 406 | 0 | 78 | 1 | 2 | foreach(), main(), defineConfig, App, DetachedView, parseInspectionSessions, parseInspectionEvents, fetchInspectionSessions, fetchInspectionEvents, InspectionSession, InspectionEvent, InspectionResult, WorkspaceMode, ThemeId, ShellStatus, bridgeBase, fetchBridgeStatus, checkVersionCompatibility, createTerminalSession, execTerminal … |
| `migrations/consolidated` | 7 | 2 | 29 | 14 | 0 | 0 | 0 | 0 | 2 | run(), sha256_file(), refs(), objset(), main(), TestHistoryVerifierV2, sha1_blob(), tree_sha(), write_backup(), TestNativeGitHardening, run_bytes(), sanitize(), make_auth_env(), git_refs(), object_identity_set(), inspect_lfs_and_submodules(), default_head(), sha256(), safe_join(), safe_ref() … |
| `web/app.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | route(), make_handler() |

### Settings / configuration / schemas / policies (5)

`ide/build.yaml`, `ide/references/vibe-prototype/aetherius-ide/package.json`, `ide/workspace/app/package.json`, `pyproject.toml`, `reports/remote-isolation-requalification-package.json`

### Plugins / extensions / adapters / connectors / skills / providers (77)

`.github/workflows/pi-agent-migration-validation.yml`, `AGENTS.md`, `agents/engineer.md`, `agents/researcher.md`, `agents/reviewer.md`, `agents/security.md`, `agents/supervisor.md`, `assessments/pi-agent-round9.json`, `assessments/pi-agent-round9.md`, `assessments/pi-agent.json`, `assessments/pi-agent.md`, `docs/GENERATIVE_AND_AGENTIC_MODES.md`, `docs/LIVE_PROVIDER_APPROVAL_OPENROUTER.md`, `docs/PROVIDER_RUNTIME_DECISION.md`, `docs/ROUND26_AGENT_BRIDGE_INTEGRATION_REPORT.md`, `extensions/aetherius_app.ts`, `extensions/harness_bridge.ts`, `extensions/mission.ts`, `extensions/receipts.ts`, `extensions/repo_batch.ts`, `extensions/repo_sync.ts`, `extensions/research_tool.ts`, `extensions/subagents.ts`, `harness/agent_bridge.py`, `harness/agent_bridge_integration.py`, `harness/agent_bridge_tools.py`, `harness/agent_runtime.py`, `harness/execution_adapters.py`, `harness/pce_adapter.py`, `harness/plugins.py`, `harness/provider_gate.py`, `harness/provider_policy_bridge.py`, `harness/provider_stream.py`, `harness/providers.py`, `harness/skills.py`, `harness/tests/test_agent_bridge_integration.py`, `harness/tests/test_benchmark_plugins.py`, `harness/tests/test_p1_modules.py`, `harness/tests/test_p2_modules.py`, `harness/tests/test_provider_accounting.py`, `harness/tests/test_provider_policy_bridge.py`, `harness/tests/test_provider_stream.py`, `harness/tests/test_roadmap_modules.py`, `harness/tests/test_skill_security_hardening.py`, `harness/tests/test_skillscan_mcp.py`, `harness/worker_adapters.py`, `ide/references/vibe-prototype/aetherius-ide/src/components/AgentSidePanel.tsx`, `ide/workspace/integration/proposal_adapter.py`, `ide/workspace/integration/tests/test_proposal_adapter.py`, `ide/workspace/integration/tests/test_proposal_adapter_mutations.py`, `ide/workspace/step4_provider.py`, `ide/workspace/step5_default_agent.py`, `migrations/consolidated/pi-agent/NATIVE_BUNDLE_POLICY.md`, `migrations/consolidated/pi-agent/Pi-Agent-9e64c8e.tar.gz`, `migrations/consolidated/pi-agent/SOURCE_MANIFEST.json`, `migrations/consolidated/pi-agent/history_restore_verify_v2.py`, `migrations/consolidated/pi-agent/metadata/branches.json`, `migrations/consolidated/pi-agent/metadata/issues.json`, `migrations/consolidated/pi-agent/metadata/pulls.json`, `migrations/consolidated/pi-agent/metadata/refs-snapshot.json`, `migrations/consolidated/pi-agent/metadata/releases.json`, `migrations/consolidated/pi-agent/native_git_backup_verify.py`, `migrations/consolidated/pi-agent/native_git_restore_only.py`, `migrations/consolidated/pi-agent/test_history_restore_verify_v2.py`, `migrations/consolidated/pi-agent/test_native_git_backup_verify.py`, `migrations/consolidated/pi-agent/verify_migration.py`, `migrations/consolidation-2026-12-25/PI_AGENT_MIGRATION.md`, `registry/PI_AGENT_BACKLOG.json`, `reports/live-provider-approval-OPENROUTER.json`, `reports/live-provider-result-OPENCODE-GO-0001.json`, `reports/live-provider-result-OPENCODE-GO-0002.json`, `reports/live-provider-result-OPENROUTER-0001.json`, `second-brain/notes/AETHERIUS-MOBILE-AGENT-FOUNDATION.md`, `second-brain/notes/research/opencode-go-endpoint-reference-for-pi-agent-gate-20261219.md`, `skills/aetherius-cloud-sync/SKILL.md`, `skills/genesis-model-build/SKILL.md`, `skills/pi-agent-engineering/SKILL.md`

### Workflows / deployment (7)

`.github/workflows/g19-qualification.yml`, `.github/workflows/isolated-worker-qualification.yml`, `.github/workflows/isolated-worker.yml`, `.github/workflows/pi-agent-migration-validation.yml`, `.github/workflows/validate.yml`, `ide/.github/workflows/ci.yml`, `ide/.github/workflows/pages.yml`

### Complete top-level folder inventory (20 roots)

`ide` (271), `harness` (182), `docs` (114), `programme` (63), `migrations` (33), `reports` (30), `registry` (19), `(root files)` (16), `second-brain` (14), `extensions` (8), `audit` (7), `assessments` (6), `.github` (5), `agents` (5), `research` (3), `skills` (3), `web` (3), `visual-studio` (2), `departments` (1), `tools` (1)


## Genesis

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `genesis_model/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `genesis_model/advanced_sim.py` | 1 | 4 | 1 | 21 | 0 | 0 | 0 | 0 | 0 | LIFConnectome, NeuromorphicSTDP, SuperfluidLightField, VirtualNanoSwarm, _finite_float() |
| `genesis_model/aetherius_bridge.py` | 1 | 2 | 3 | 5 | 0 | 0 | 0 | 0 | 0 | AetheriusBackend, AgentBridgeToolExecutor, _chat(), _ab_handler_factory(), register_agent_bridge_tools() |
| `genesis_model/agent.py` | 1 | 6 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | Backend, GenesisModelBackend, ScriptedBackend, AgentEvent, AgentResult, GenesisAgent, _result_payload() |
| `genesis_model/agent_approval.py` | 1 | 4 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | AgentIdentity, ApprovalRequest, ApprovalToken, AgentApprovalHook |
| `genesis_model/checkpoint.py` | 1 | 1 | 6 | 1 | 0 | 0 | 0 | 0 | 0 | CheckpointMeta, corpus_digest(), save_checkpoint(), load_checkpoint(), load_optimizer_state(), inspect_checkpoint(), write_manifest() |
| `genesis_model/cli.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | build_parser(), _run_doctor(), _run_chat(), main() |
| `genesis_model/communication_bridge.py` | 1 | 13 | 7 | 22 | 0 | 0 | 0 | 0 | 0 | EnvelopeError, GobbleSpecMissing, ATSMAdapter, MCPAdapter, A2AAdapter, FIPAACLAdapter, KQMLAdapter, AgentSpeakAdapter, GobbleAdapter, PolicyDecision, DefaultPolicyGate, AuditEvent, LoopbackBus, canonical_json(), content_hash(), _new_id(), make_envelope(), validate_envelope(), default_adapters(), describe_languages() … |
| `genesis_model/config.py` | 1 | 2 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | VisionConfig, ModelConfig, estimate_parameters() |
| `genesis_model/coordination.py` | 1 | 5 | 2 | 9 | 0 | 0 | 0 | 0 | 0 | AgentCard, SpecialistRegistry, TaskAuction, Consensus, ArbitrationResult, detect_deadlock(), arbitrate_conflict() |
| `genesis_model/corpus.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | expand_paths(), iter_documents(), _record_text(), sha256_file(), document_sample(), corpus_manifest() |
| `genesis_model/data.py` | 1 | 6 | 6 | 15 | 0 | 0 | 0 | 0 | 0 | PackedTextDataset, MemmapTokenDataset, ChatSFTDataset, ShapeSample, SyntheticShapes, MultimodalCaptionDataset, tokenize_to_shard(), make_shape_image(), collate_text(), collate_multimodal(), read_jsonl(), write_jsonl() |
| `genesis_model/eval.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | EvalReport, perplexity(), tool_format_accuracy(), decode_throughput(), run_evaluation() |
| `genesis_model/generate.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | generate_text(), stream_text() |
| `genesis_model/hive_knowledge.py` | 1 | 1 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | KnowledgeGraphStore, stable_node_id(), stable_edge_id() |
| `genesis_model/hybrid_memory.py` | 1 | 2 | 4 | 7 | 0 | 0 | 0 | 0 | 0 | MemoryRecord, HybridGraphMemory, tokenize(), embed(), cosine(), lexical_overlap() |
| `genesis_model/identity.py` | 1 | 3 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | IdentityVersion, IdentityError, PersistentIdentity, canonical(), sha256_hex() |
| `genesis_model/lowbit_codec.py` | 1 | 5 | 6 | 10 | 0 | 0 | 0 | 0 | 0 | TernaryCodec, BinaryCodec, FourBitCodec, PatternStats, PatternCodec, _header(), _block_bytes_for_trits(), _pack_nibbles(), _unpack_nibbles(), measured_bits_per_weight(), benchmark_synthetic() |
| `genesis_model/lowbit_layers.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | _values(), ternary_absmean_scale(), quantize_ternary(), dequantize_ternary(), quantize_binary(), quantize_four_bit(), dequantize_symmetric(), ste_forward(), packed_size(), quantisation_error() |
| `genesis_model/memory_layers.py` | 1 | 3 | 2 | 16 | 0 | 0 | 0 | 0 | 0 | MemoryError, MemoryItem, LayeredMemoryStore, _now(), _sha() |
| `genesis_model/metacognition.py` | 1 | 2 | 5 | 4 | 0 | 0 | 0 | 0 | 0 | Reflection, ReflectionLog, brier_score(), expected_calibration_error(), should_abstain(), select_active_learning(), detect_contradictions() |
| `genesis_model/model.py` | 1 | 7 | 3 | 20 | 0 | 0 | 0 | 0 | 0 | RMSNorm, KVCache, Attention, SwiGLU, Block, VisionEncoder, GenesisModel, build_rope(), rotate_half(), apply_rope() |
| `genesis_model/native_hive.py` | 1 | 15 | 1 | 27 | 0 | 0 | 0 | 0 | 0 | HiveError, ModelOption, HardwareProfile, ActivityRecord, IdempotentActivityLog, Preflight, Fact, SharedBlackboard, WorktreeLeases, Task, TaskBoard, Role, RoleRegistry, Specialist, NativeHiveMind, select_model_stack() |
| `genesis_model/organism_sim.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | OrganismState, DigitalOrganism |
| `genesis_model/platform_services.py` | 1 | 11 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | ServiceError, PermissionGate, StorageService, EventBus, SearchService, LedgerEntry, PracticePayments, NotificationService, SchedulingService, MarketplaceService, PlatformServices |
| `genesis_model/server.py` | 1 | 1 | 2 | 3 | 0 | 0 | 0 | 0 | 2 | GenesisRuntime, make_handler(), serve() |
| `genesis_model/tokenizer.py` | 1 | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | Tokenizer, _merge_doc() |
| `genesis_model/tools.py` | 1 | 6 | 13 | 11 | 0 | 0 | 0 | 0 | 0 | ToolError, ToolCall, ToolResult, ToolContext, ToolSpec, ToolRegistry, _validate_arguments(), _safe_eval(), calculator(), list_dir(), read_file(), write_file(), search_files(), now(), http_get(), default_registry(), parse_tool_calls(), _parse_call_json(), render_tool_result() |
| `genesis_model/train.py` | 1 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | TrainConfig, _resolve_device(), _move_optimizer_state(), _lr_at(), _build_tokenizer(), train(), _save(), _cycle(), demo_sft_records() |
| `genesis_model/world_sim.py` | 1 | 2 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | WorldState, PersistentWorld |
| `migrations/consolidated` | 64 | 107 | 166 | 342 | 0 | 0 | 0 | 0 | 2 | tiny_config(), test_forward_shapes_and_loss(), test_vision_prefix(), test_gradients_reach_vision_patch_embedding(), test_kv_cache_matches_full_forward(), test_generate_extends_sequence(), test_generate_top_p_sampling_stays_in_vocab(), test_agent_executes_one_tool_then_answers(), test_agent_stops_at_max_steps(), test_agent_reports_tool_error_to_model(), OrganismTests, AgentApprovalTests, test_round_trip_multilingual(), test_special_tokens_round_trip(), test_save_load(), test_chat_template_contains_roles(), test_rejects_bad_vocab(), _naive_encode_bytes(), test_fast_encoder_matches_the_merge_rule(), CoordinationTests … |
| `migrations/consolidation-2026-12-25` | 2 | 1 | 9 | 15 | 0 | 0 | 0 | 0 | 0 | safe_rel(), inside(), no_symlink_components(), validate_manifest(), verify_archive(), verify(), main(), TestVerifier, make_archive(), write_repo() |
| `migrations/history-backups` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sha1_blob(), safe_join(), load(), main() |
| `scripts/eval_heldout.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sha256_file(), training_plan(), overlap_report(), main() |
| `scripts/extend_context.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/fetch_gutenberg.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | sha256(), fetch(), parse_metadata(), clean_text(), make_record(), main() |
| `scripts/gen_sft_corpus.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | rec(), calc(), listdir(), readfile(), writefile(), searchfiles(), now_fn(), httpget(), build(), main() |
| `scripts/index_master_prompt.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/local_train.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _corpus_digest(), _learning_rate(), main() |
| `scripts/prepare_master_subset.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/sft_tool.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/smoke_test.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/tokenize_corpus.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/train_preset.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/validate_sft.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | realistic_tool_check(), main() |
| `tests/conftest.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `tests/test_advanced_sim.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | AdvancedSimTests |
| `tests/test_agent.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | test_agent_executes_one_tool_then_answers(), test_agent_stops_at_max_steps(), test_agent_reports_tool_error_to_model() |
| `tests/test_agent_approval.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AgentApprovalTests |
| `tests/test_communication_bridge.py` | 1 | 3 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | EnvelopeTests, AdapterTests, LoopbackBusTests |
| `tests/test_coordination.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | CoordinationTests |
| `tests/test_data.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | test_packed_text_blocks_are_shifted(), test_memmap_shard_roundtrip(), test_memmap_rejects_out_of_range() |
| `tests/test_heldout_overlap.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | sha256(), test_no_heldout_file_is_in_the_training_plan(), test_the_plan_names_every_excluded_heldout_file() |
| `tests/test_hive_knowledge.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HiveKnowledgeTests |
| `tests/test_hybrid_memory.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HybridMemoryTests |
| `tests/test_identity.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IdentityTests |
| `tests/test_local.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | test_local_presets_fit_a_4gb_card(), test_corpus_discovery_and_sample(), test_resume_continues_step_and_token_counts(), test_time_limit_keeps_a_checkpoint() |
| `tests/test_lowbit_codec.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | LowBitCodecTests |
| `tests/test_lowbit_layers.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | LowBitLayerTests |
| `tests/test_memory_layers.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | MemoryLayerTests |
| `tests/test_metacognition.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | MetacognitionTests |
| `tests/test_model.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | tiny_config(), test_forward_shapes_and_loss(), test_vision_prefix(), test_gradients_reach_vision_patch_embedding(), test_kv_cache_matches_full_forward(), test_generate_extends_sequence(), test_generate_top_p_sampling_stays_in_vocab() |
| `tests/test_native_hive.py` | 1 | 1 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | TestNativeHive |
| `tests/test_organism_sim.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | OrganismTests |
| `tests/test_platform_services.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | PlatformServiceTests |
| `tests/test_tokenizer.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | test_round_trip_multilingual(), test_special_tokens_round_trip(), test_save_load(), test_chat_template_contains_roles(), test_rejects_bad_vocab(), _naive_encode_bytes(), test_fast_encoder_matches_the_merge_rule() |
| `tests/test_tools.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | test_calculator_and_injection_rejected(), test_path_escape_denied(), test_write_requires_approval(), test_schema_validation(), test_parse_native_and_fenced(), test_parse_rejects_malformed() |
| `tests/test_training.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | test_training_reduces_loss_and_reloads(), test_training_from_memmap_shard() |
| `tests/test_world_sim.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | WorldTests |

### Settings / configuration / schemas / policies (1)

`pyproject.toml`

### Plugins / extensions / adapters / connectors / skills / providers (2)

`genesis_model/agent.py`, `tests/test_agent.py`

### Workflows / deployment (0)



### Complete top-level folder inventory (10 roots)

`docs` (65), `genesis_model` (16), `scripts` (13), `(root files)` (11), `tests` (9), `configs` (3), `data` (3), `registry` (3), `reports` (3), `resources` (1)


## Agent-Bridge

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 134 | 401 | 427 | 1001 | 2 | 0 | 0 | 4 | 2 | foreach(), ChainEvent, ExecutionObserver, _now(), has_cycle(), TaskStatus, EvidenceKind, TaskBudget, TaskRecord, Evidence, EvidenceLedger, RetryPolicy, DurableTaskGraph, CheckpointManager, RecoveryManager, WorkerInfo, WorkerRegistry, WorkQueue, QueueDecisionEngine, MerkleNode … |
| `agent/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `agent/agent_core.py` | 1 | 3 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | AgentStep, AgentPlan, AgentCore |
| `agent/agent_loop.py` | 1 | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | AgentLoop |
| `agent/agent_session.py` | 1 | 3 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | SessionConfig, SessionState, AgentSession, create_session_id() |
| `agent/default_agent.py` | 1 | 2 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | AgentRegistries, DefaultAgent, create_default_agent() |
| `agents/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `agents/descriptor.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | AgentDescriptor |
| `agents/discovery.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | DiscoveryProbe, AgentAdapterRegistry, AgentDiscoveryManager |
| `agents/protocol.py` | 1 | 2 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | ProtocolDefinition, ProtocolRegistry |
| `agents/registry.py` | 1 | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | AgentRegistry |
| `agents/router.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | AgentRouter |
| `avatar/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `avatar/capture.py` | 1 | 3 | 6 | 7 | 0 | 0 | 0 | 0 | 0 | CaptureFrame, GuidedCaptureSession, PhotoTo3DProvider, _write_fixture_frame(), capture_view(), derive_from_capture(), discard_raw(), finalize_capture(), upload_photo_reference() |
| `avatar/creator.py` | 1 | 5 | 3 | 21 | 0 | 0 | 0 | 0 | 0 | AppearanceProfile, VoiceSelection, PersonaProfile, AvatarCreator, PresetStore, support_for(), suggest_voices(), list_presets() |
| `avatar/protocol.py` | 1 | 2 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | AvatarEvent, AvatarProfile, amplitude_to_jaw() |
| `benchmarks/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `benchmarks/benchmark_history.py` | 1 | 3 | 0 | 23 | 0 | 0 | 0 | 0 | 0 | BenchmarkStore, BenchmarkHistory, ModelBenchmarkSummary |
| `benchmarks/benchmark_runner.py` | 1 | 3 | 1 | 15 | 0 | 0 | 0 | 0 | 0 | BenchmarkTest, ResourceMonitor, BenchmarkRunner, create_ollama_provider() |
| `benchmarks/benchmark_schema.py` | 1 | 5 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | BenchmarkObservation, BenchmarkResult, BenchmarkProfile, CalibrationOverride, CalibrationReport |
| `benchmarks/calibration_engine.py` | 1 | 2 | 1 | 13 | 0 | 0 | 0 | 0 | 0 | HardwareRecommendation, CalibrationEngine, create_hardware_recommendation_from_tuner() |
| `comms/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `comms/fabric.py` | 1 | 12 | 7 | 8 | 0 | 0 | 0 | 0 | 0 | FabricError, UnknownChannel, UnsupportedCapability, ConsentRequired, AuthorizationRequired, ProviderRequired, DuplicateMessage, MessageConflict, ChannelProfile, ConsentLedger, MessageProvider, LoopbackMessageProvider, _scan_banned(), _non_empty(), normalize_envelope(), normalize_inbound(), check_capabilities(), route_message(), dispatch_routed() |
| `comms/telephone.py` | 1 | 4 | 0 | 21 | 0 | 0 | 0 | 0 | 0 | CallSession, CallProvider, LoopbackCallProvider, TelephoneAgent |
| `compat/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `compat/modes.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | select_modes() |
| `compat/negotiation.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | negotiate_tools(), compact_prompt(), expand_via_search() |
| `compat/probe.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | ModelCapabilityProbe |
| `compat/translator.py` | 1 | 2 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | TranslationResult, LegacyActionTranslator |
| `compute/acquisition_queue.py` | 1 | 2 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | AppRecord, AcquisitionQueue |
| `compute/agent_message.py` | 1 | 5 | 6 | 5 | 0 | 0 | 0 | 0 | 0 | Intent, DeliveryState, ClaimType, Capability, AgentMessage, build_task_assign(), build_ack(), build_task_start(), build_task_complete(), build_heartbeat(), build_handoff() |
| `compute/agent_message_bus.py` | 1 | 2 | 2 | 27 | 0 | 0 | 0 | 0 | 0 | DeliveryError, AgentMessageBus, is_valid_transition(), transition() |
| `compute/ai_gateway.py` | 1 | 1 | 2 | 16 | 0 | 0 | 0 | 0 | 0 | AetheriusGateway, routing_decision_target(), create_gateway() |
| `compute/bridge_lifecycle.py` | 1 | 4 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | LifecycleState, EvidenceChannel, EvidenceRecord, LifecycleEvidence |
| `compute/bridge_loop.py` | 1 | 3 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | LoopStepRecord, TaskRunRecord, BridgeAutonomousLoop |
| `compute/bridge_scope.py` | 1 | 3 | 2 | 11 | 0 | 0 | 0 | 0 | 0 | WorkerScope, ScopeViolation, ScopeGuard, normalize_scope(), scopes_equal() |
| `compute/bridge_standing_loop.py` | 1 | 3 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | StandingStep, StandingRun, StandingAutonomousLoop |
| `compute/bridge_supervisor.py` | 1 | 2 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | TaskLifecycle, BridgeSupervisor |
| `compute/compute_runtime_audit.py` | 1 | 5 | 2 | 10 | 0 | 0 | 0 | 0 | 0 | RuntimeState, ReuseDecision, RuntimeRecord, RuntimeProber, ComputeRuntimeAudit, _probe_command(), low_bit_evidence_state() |
| `compute/cost_engine.py` | 1 | 4 | 1 | 18 | 0 | 0 | 0 | 0 | 0 | ProviderCostState, Budget, CostRecord, CostEngine, default_cost_engine() |
| `compute/distributed_tracing.py` | 1 | 4 | 3 | 20 | 0 | 0 | 0 | 0 | 0 | Span, DistributedTracer, TraceContext, InferenceTrace, _utc_now(), _elapsed_ms(), trace_inference_path() |
| `compute/enterprise_team.py` | 1 | 8 | 6 | 60 | 0 | 0 | 0 | 0 | 0 | TextCommunicationInterface, VoiceCommunicationInterface, VideoCommunicationInterface, WorkerStatus, Specialist, HandoffContext, TeamConfig, EnterpriseTeam, form_team(), form_solo_team(), form_team_local(), form_team_cloud(), form_team_hybrid(), form_team_federated() |
| `compute/error_taxonomy.py` | 1 | 3 | 5 | 7 | 0 | 0 | 0 | 0 | 0 | ProviderCapabilities, UnsupportedCapabilityError, NormalizedProviderError, normalize_error(), is_retryable(), should_failover(), requires_owner(), routing_action() |
| `compute/execution_target_registry.py` | 1 | 3 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | AcceleratorSpec, ExecutionTargetRecord, ExecutionTargetRegistry, seed_local_targets() |
| `compute/instance_registry.py` | 1 | 2 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | InstanceRecord, InstanceRegistry |
| `compute/local_team_executor.py` | 1 | 3 | 4 | 9 | 0 | 0 | 0 | 0 | 0 | ResourceBudget, WorkerResult, LocalTeamExecutor, _pick_installed_model(), run_solo_baseline(), compare_solo_vs_team(), main() |
| `compute/ollama_provider_v2.py` | 1 | 12 | 1 | 28 | 0 | 0 | 0 | 0 | 0 | ModelCapabilities, LeasePolicy, ModelOwnership, ModelLease, OllamaUnavailableError, OllamaProviderV2, OllamaModelUnavailableError, OllamaAuthError, OllamaRateLimitError, OllamaTimeoutError, OllamaRequestError, OllamaUnsupportedCapabilityError, normalize_ollama_error() |
| `compute/project_lanes.py` | 1 | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | LaneSnapshot, StarvationReport, compute_starvation(), lane_assignments() |
| `compute/provider_adapters.py` | 1 | 2 | 1 | 9 | 0 | 0 | 0 | 0 | 0 | ProviderAdapter, ProviderAdapterRegistry, build_default_registry() |
| `compute/providers.py` | 1 | 3 | 2 | 6 | 0 | 0 | 0 | 0 | 0 | ComputeRecord, ComputeDecision, ComputeRegistry, probe_ollama(), route_compute() |
| `compute/supervision.py` | 1 | 4 | 1 | 25 | 0 | 0 | 0 | 0 | 0 | WorkerRecord, Handoff, Gap, Supervisor, _now() |
| `compute/team_execution_fabric.py` | 1 | 11 | 0 | 47 | 0 | 0 | 0 | 0 | 0 | TeamExecutionMode, MessageType, AgentProtocolMessage, WorkerPool, TeamRoom, CommunicationInterface, CommunicationInterfaceRegistry, TeamProvider, TeamMetrics, TaskDAGNode, MessageBus |
| `compute/team_registry.py` | 1 | 6 | 3 | 41 | 0 | 0 | 0 | 0 | 0 | RaciAssignment, WorkerCareerRecord, TeamRecord, HandoffRecord, ProvenanceError, TeamRegistry, department_for_role(), new_worker(), new_team() |
| `compute/tracing.py` | 1 | 3 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | Span, Trace, TraceCollector, create_trace() |
| `compute/worker_bridge_adapters.py` | 1 | 5 | 1 | 60 | 0 | 0 | 0 | 0 | 0 | WorkerAdapterInterface, OpenCodeAdapter, CodexAdapter, InternalAgentAdapter, GuiAgentAdapter, resolve_executable() |
| `data_fabric/data_policy_engine.py` | 1 | 5 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | DataAction, ExecutionLocation, AccessDecision, DataPolicyRule, DataPolicyEngine |
| `data_fabric/data_service_adapter.py` | 1 | 3 | 0 | 25 | 0 | 0 | 0 | 0 | 0 | DataServiceAdapter, LocalFileAdapter, DataServiceAdapterRegistry |
| `data_fabric/data_service_registry.py` | 1 | 6 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | AppState, DataClass, SourceModel, SourceType, DataServiceEntry, DataServiceRegistry |
| `data_fabric/default_registry.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 1 | _resolve_user_local_path(), build_default_registry(), load_or_build_registry() |
| `delegation_test_fixtures/add_function.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | add(), test_add() |
| `delegation_test_fixtures/closure_task.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | total(), test_total() |
| `delegation_test_fixtures/fibonacci.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | calculate_fibonacci(), test_fibonacci() |
| `device/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `device/device_profile.py` | 1 | 11 | 0 | 18 | 0 | 0 | 0 | 0 | 0 | CPUInfo, GPUInfo, AcceleratorInfo, MemoryInfo, StorageInfo, BatteryInfo, NetworkInfo, DisplayInfo, MediaInfo, PackageManagerInfo, DeviceCapabilityProfile |
| `device/device_profiler.py` | 1 | 1 | 0 | 18 | 0 | 0 | 0 | 0 | 1 | DeviceProfiler |
| `device/hardware_profiler.py` | 1 | 1 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | HardwareProfiler |
| `device/runtime_tuner.py` | 1 | 2 | 0 | 22 | 0 | 0 | 0 | 0 | 0 | TuningParameters, RuntimeTuner |
| `examples/basic` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `examples/local-model` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `examples/tool-use` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `ides/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `ides/descriptor.py` | 1 | 2 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IDEScriptor, WorkspaceDescriptor |
| `ides/discovery.py` | 1 | 3 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | IDEDiscoveryProbe, IDEAdapterRegistry, IDEDiscoveryManager |
| `ides/embedding.py` | 1 | 4 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | HostSelection, HostContext, DiffApproval, ReferenceIDEAdapter |
| `ides/registry.py` | 1 | 2 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | IDERegistry, WorkspaceRegistry |
| `ides/router.py` | 1 | 2 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | IDERoutingDecision, IDERouter |
| `knowledge_fabric/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `knowledge_fabric/context_broker.py` | 1 | 3 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | ContextPackage, ContextRequest, ContextBroker |
| `knowledge_fabric/conversation_adapters.py` | 1 | 15 | 3 | 29 | 0 | 0 | 0 | 0 | 0 | AccessMode, UnsupportedCapabilityError, ConversationMessage, ConversationRecord, ConversationSourceAdapter, GenericConversationExportAdapter, _LivePlatformAdapter, ChatGPTAdapter, ClaudeAdapter, ManusAdapter, KimiAdapter, DeepSeekAdapter, HermesAdapter, OpenCodeAdapter, OpenClawAdapter, hash_text(), build_conversation_registry(), registry_summary() |
| `knowledge_fabric/fork_catalog.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | get_repo_classification(), get_repo_decision(), list_mat_repos() |
| `knowledge_fabric/github_adapter.py` | 1 | 4 | 0 | 21 | 0 | 0 | 0 | 0 | 0 | GitHubRepoInfo, GitHubAdapter, FileIngestionAdapter, ImageIngestionAdapter |
| `knowledge_fabric/repo_ingestion.py` | 1 | 2 | 4 | 6 | 0 | 0 | 0 | 0 | 0 | RepositoryKnowledgeRecord, ChangeDetector, utc_now(), stable_repo_id(), metadata_hash(), classify_status() |
| `knowledge_fabric/source_adapter.py` | 1 | 2 | 2 | 14 | 0 | 0 | 0 | 0 | 0 | SourceMetadata, KnowledgeSourceAdapter, compute_content_hash(), stable_source_id() |
| `knowledge_fabric/source_provenance.py` | 1 | 3 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | SourceReference, ProvenanceRecord, DerivedKnowledge |
| `migration/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `migration/auditor.py` | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | AuditorUnavailable, upstream_default_branch(), gh_available(), _gh(), probe_repo(), apply_audit(), audit_batch(), detect_unique_commits() |
| `migration/evidence_paths.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | read_raw(), write_raw(), read_resolved(), write_resolved(), resolved_stats(), assert_not_degraded() |
| `migration/manifest.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | build_manifest(), write_manifest() |
| `migration/provenance.py` | 1 | 6 | 3 | 22 | 0 | 0 | 0 | 0 | 0 | GateError, UpstreamFacts, UniqueCommitEvidence, DestinationEvidence, ProvenanceRecord, ProvenanceRegistry, load_catalog(), records_from_catalog(), catalog_coverage() |
| `migration/unique_audit.py` | 1 | 2 | 2 | 4 | 0 | 0 | 0 | 0 | 0 | UniqueContentClass, SafeDeleteVerdict, classify_unique_content(), fork_vs_upstream() |
| `models/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `models/backlog_reconciliation.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _norm(), _hash(), _has_any(), classify(), reconcile() |
| `models/capability_discovery.py` | 1 | 2 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | CapabilityTestSuite, ModelCapabilityDiscoverer, run_full_capability_discovery() |
| `models/fe_migration_map.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _sha_small(), walk_holdings(), build() |
| `models/health.py` | 1 | 5 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | HealthState, BreakerConfig, BreakerRecord, CircuitBreaker, ProviderHealthRegistry |
| `models/inference_contract.py` | 1 | 10 | 4 | 15 | 0 | 0 | 0 | 0 | 0 | ToolParameter, AetheriusToolCall, AetheriusToolResult, AetheriusUsageRecord, AetheriusProviderError, AetheriusModelError, AetheriusInferenceEvent, AetheriusRoutingDecision, AetheriusInferenceRequest, AetheriusInferenceResponse, _now(), _new_id(), is_retryable_error(), is_non_retryable_error() |
| `models/ingestion_audit.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | sha256_of(), conversation_heuristic(), timestamps_heuristic(), looks_like_conversation(), audit(), _write_md(), sweep_missed_sources() |
| `models/knowledge_ingestion.py` | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | KnowledgeEntry, classify_category(), detect_project_relevance(), extract_tags(), process_conversation_file(), ingest_ai_conversations(), _make_message_entry(), parse_conversation_json_exports() |
| `models/learning_report.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _load(), _sample(), generate() |
| `models/model_registry.py` | 1 | 2 | 0 | 21 | 0 | 0 | 0 | 0 | 0 | ModelRecord, ModelRegistry |
| `models/model_roles.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `models/model_router.py` | 1 | 2 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | RoutingDecision, ModelRouter |
| `models/provider_adapter.py` | 1 | 3 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | RateLimitInfo, ProviderResponse, ProviderAdapter |
| `models/provider_adapter_v2.py` | 1 | 5 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | V2Capabilities, NormalizedProviderError, V2InferenceRequest, V2InferenceResponse, ProviderAdapterV2, register_v2_capabilities(), is_provider_v2_ready() |
| `models/provider_registry.py` | 1 | 2 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | ProviderRecord, ProviderRegistry |
| `models/providers` | 11 | 10 | 10 | 84 | 0 | 0 | 0 | 0 | 0 | OpenAICompatibleProvider, create_openai_compatible_provider_record(), DeepSeekProvider, create_deepseek_provider_record(), OpenAIProvider, create_openai_provider_record(), KimiProvider, create_kimi_provider_record(), OllamaProvider, create_ollama_provider_record(), LlamaCppProvider, create_llama_cpp_provider_record(), AnthropicProvider, create_anthropic_provider_record(), CopilotProvider, create_copilot_provider_record(), LMStudioProvider, create_lm_studio_provider_record(), GeminiProvider, create_gemini_provider_record() … |
| `models/review_resolution.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _has_real_credential(), resolve() |
| `multimodal/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `multimodal/image_providers.py` | 1 | 4 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | GenerationRequest, EditRequest, ImageEndpoint, CompatibleImageAdapter, discover() |
| `multimodal/ocr.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | is_available(), _quote_path(), recognize(), render_fixture_text() |
| `multimodal/probes.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | probe_tesseract(), probe_image_endpoint(), probe_sapi_voices() |
| `multimodal/router.py` | 1 | 3 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | ModalityBackend, ModalityRoute, MultimodalRouter, local_backends_from_registries() |
| `multimodal/speech_profile.py` | 1 | 5 | 3 | 7 | 0 | 0 | 0 | 0 | 0 | SpeechProfileError, SpeechPrivacy, SpeechLicence, SpeechBackendProfile, SpeechProfileRegistry, validate_profile(), attach_profiles(), detect_sapi_profile() |
| `multimodal/stt.py` | 1 | 3 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | TranscriptionResult, STTBackend, WhisperCompatibleAdapter, probe_local() |
| `nodes/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `nodes/node_descriptor.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | NodeDescriptor |
| `nodes/node_factory.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | node_from_device_profile() |
| `nodes/node_registry.py` | 1 | 1 | 0 | 20 | 0 | 0 | 0 | 0 | 0 | NodeRegistry |
| `nodes/node_router.py` | 1 | 3 | 1 | 15 | 0 | 0 | 0 | 0 | 0 | TaskRequirements, RoutingDecision, NodeRouter, create_node_router() |
| `nodes/node_server.py` | 1 | 2 | 3 | 11 | 0 | 0 | 0 | 0 | 0 | NodeServerState, Handler, build_capability_summary(), node_api_schema(), serve_node() |
| `nodes/node_transport.py` | 1 | 11 | 5 | 44 | 0 | 0 | 0 | 0 | 0 | NodeProtocolInfo, TaskEnvelope, ResultEnvelope, ReplayGuard, PairingAttempt, PairingManager, CredentialStore, DevFileCredentialStore, WindowsCredentialManagerStore, TlsConfig, HttpNodeTransport, negotiate_protocol(), privacy_allows_send(), ensure_loopback_or_raise(), challenge_response(), audit_event() |
| `nodes/supervisor.py` | 1 | 3 | 14 | 15 | 0 | 0 | 0 | 0 | 0 | SourceFact, SupervisorState, _SupHandler, _now_iso(), _now(), fact(), not_exposed(), deferred(), read_git_state(), read_ollama_state(), read_team_registry(), _run_cli(), read_opencode_sessions(), read_opencode_session(), create_supervisor_state(), refresh_snapshot(), build_supervisor_server() |
| `nodes/task_delegator.py` | 1 | 5 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | DelegationRequest, DelegationResult, DelegationStatus, NodeTransport, TaskDelegator, create_task_delegator() |
| `nodes/trust_registry.py` | 1 | 2 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | TrustRecord, TrustRegistry, create_trust_registry() |
| `reference_agent_shell/mock_runtime.py` | 1 | 1 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | MockProvider, factory_for() |
| `reference_agent_shell/prefs.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | Prefs |
| `reference_agent_shell/shell.py` | 1 | 2 | 1 | 57 | 0 | 0 | 0 | 0 | 0 | Shell, EmbeddedClient, main() |
| `reference_agent_shell/views.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | safe(), safe_html(), event_line(), dashboard(), approval_card(), scorecard_view() |
| `resources/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `resources/balancer.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | AdaptiveBalancer |
| `resources/classifier.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | WorkloadClassifier |
| `resources/descriptors.py` | 1 | 4 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | ResourceDescriptor, WorkloadDescriptor, PressureState, PlacementDecision |
| `resources/monitor.py` | 1 | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | PressureMonitor |
| `resources/pool.py` | 1 | 1 | 2 | 8 | 0 | 0 | 0 | 0 | 0 | ResourcePool, pool_from_device_profile(), remote_node_resource() |
| `resources/scheduler.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | ResourceScheduler |
| `runtimes/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `runtimes/discovery.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | RuntimeDescriptor, LocalRuntimeDiscovery |
| `scripts/analyse_owner_work_source.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | gh(), default_branch(), fetch_compare(), classify_patch(), classify_language(), cluster_isaaclab(), analyse(), recommend(), main() |
| `scripts/audit_owner_work.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | gh(), classify_path(), audit_fork(), default_branch(), main() |
| `scripts/audit_unique_commits.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | audit_one(), main() |
| `scripts/build_predecessor_matrix.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/build_reports.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _load(), _catalog(), main() |
| `scripts/check_unique_commits.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | compare(), main() |
| `scripts/create_verification_env.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | venv_python(), sha256(), run(), main() |
| `scripts/fetch_live_estate.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | fetch_page(), main() |
| `scripts/ingest_repo_knowledge.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | main(), utc_now_safe() |
| `scripts/prepare_rotation_refs.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | build_rotation_references(), register_rotation_references(), rotation_status(), main() |
| `scripts/reconcile_estate.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/resolve_upstreams.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | resolve(), main() |
| `scripts/run_compat_acceptance.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _ollama_generate(), main() |
| `scripts/run_default_agent_autonomy.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | ollama_tags(), ollama_generate(), extract_fenced(), main() |
| `scripts/run_fork_audit.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 1 | _default_catalog(), main() |
| `scripts/run_gate_e2e.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/run_live_closure.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/run_owner_e2e.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/run_real_resource_acceptance.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _ollama_stream(), _sys_snapshot(), _file_phase(), _test_phase(), main() |
| `scripts/run_realtime_acceptance.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | ollama_token_stream(), real_tts_first_audio(), main() |
| `scripts/run_resource_balance_acceptance.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _make_fixture_files(), _index_file(), _cpu_slice(), main() |
| `scripts/run_reviewer_fix_e2e.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/run_v07_full_local_acceptance.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | run_windows_acceptance(), run_full_suite(), count_test_files(), main() |
| `scripts/run_v08_acceptance.py` | 1 | 0 | 20 | 0 | 0 | 0 | 0 | 0 | 0 | check(), _resources(), _compat(), _text(), _vision(), _ocr(), _image(), _tts(), _stt(), _voice(), _email(), _telephony(), _avatar(), _chat(), _work(), _ide(), _regression(), _security(), _performance(), main() … |
| `scripts/run_windows_v07_acceptance.py` | 1 | 0 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | check(), _device(), _runtimes(), _models(), _bench(), _ides(), _agents(), _browser(), _tts(), _stt(), _vision(), _image(), _ffmpeg(), _audio(), _ocr(), _package_policy(), _gui(), _owner(), _profiles(), _node() … |
| `scripts/supervisor_acceptance_demo.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | get() |
| `security/credential_broker.py` | 1 | 6 | 0 | 45 | 0 | 0 | 0 | 0 | 1 | AuditEvent, CredentialReference, VaultAdapter, CredentialBroker, InMemoryVaultAdapter, KeePassAdapter |
| `security/keepass_bridge.py` | 1 | 2 | 3 | 13 | 0 | 0 | 0 | 0 | 2 | KeePassBridgeError, KeePassBridge, _repo_root(), find_interpreter(), find_database() |
| `security/keepass_bridge_worker.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _fail(), _entry_view(), _load(), handle(), main() |
| `security/vault_adapters.py` | 1 | 2 | 0 | 23 | 0 | 0 | 0 | 0 | 0 | ProtonPassAdapter, BitwardenAdapter |
| `tests/bridge_scope_contract_test.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | test_bridge_scope_contract() |
| `tests/conftest.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | _fresh_policy_engine() |
| `tests/helpers.py` | 1 | 2 | 4 | 5 | 0 | 0 | 0 | 0 | 0 | FakeProvider, RoleFakeProviders, tracked_files(), model_runtime_available(), model_runtime_has(), package_installed() |
| `tests/node_test_server.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _parse_args(), main() |
| `tests/test_acquisition_and_lanes.py` | 1 | 2 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | TestAcquisitionQueue, TestProjectLanes |
| `tests/test_acquisition_queue.py` | 1 | 6 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | TestSources, TestAdaptation, TestQueueEngine, TestRealQueueResume, TestStaticScannerE2E, TestRouterFallbackReal |
| `tests/test_action_id_uniqueness.py` | 1 | 3 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | ActionIdUniqueness, ExecutorIdempotency, CrossTaskExecution |
| `tests/test_action_matrix.py` | 1 | 1 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | ActionMatrixTests, make_executor() |
| `tests/test_actions_intake.py` | 1 | 9 | 0 | 47 | 0 | 0 | 0 | 0 | 0 | LiveIntake, IntakeBase, TestIntakeValidation, TestIntakeExecution, TestIntakeAuthority, TestIntakeOwnerAuthorized, TestIntakeReplay, TestIntakeMultiResource, TestIntakeEffectTruth |
| `tests/test_actions_intake_mutations.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | MutationSensitivity |
| `tests/test_agent_bridge.py` | 1 | 9 | 2 | 43 | 0 | 0 | 0 | 0 | 0 | TestMessageSchema, TestDeliveryStateMachine, TestDurableBus, TestClaimTypes, TestAdapterInterface, TestBridgeSupervisor, TestHeartbeat, TestHandoff, TestFullLifecycle, _make_bus(), _task_assign() |
| `tests/test_agent_build.py` | 1 | 2 | 1 | 12 | 0 | 0 | 0 | 0 | 0 | TestAgentRouter, TestBuildPipeline, _w() |
| `tests/test_agent_discovery.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | AgentDiscoveryTests |
| `tests/test_ai_gateway_and_knowledge_fabric.py` | 1 | 0 | 23 | 0 | 0 | 0 | 0 | 0 | 0 | test_gateway_creation(), test_gateway_routes(), test_gateway_health(), test_gateway_secret_local_only_blocks_remote(), test_gateway_confidential_blocks_remote_cloud(), test_gateway_routing_dry_run(), test_gateway_local_preference(), test_gateway_no_model_found(), test_context_broker_creation(), test_context_broker_register_adapter(), test_context_broker_adapter_failure_graceful(), test_context_package_privacy_filter(), test_context_package_role_based(), test_context_package_scoping(), test_source_metadata_hash(), test_provenance_record(), test_github_adapter_authenticated(), test_github_adapter_unreachable_graceful(), test_file_ingestion_adapter(), test_file_ingestion_search() … |
| `tests/test_ai_gateway_and_knowledge_fabric_v2.py` | 1 | 0 | 25 | 0 | 0 | 0 | 0 | 0 | 0 | test_enterprise_team_nine_roles(), test_enterprise_team_dynamic_formation(), test_enterprise_team_handoff(), test_enterprise_team_optional_worker_failure(), test_enterprise_team_abc_handoff(), test_trace_collector_spans(), test_trace_collector_error(), test_trace_collector_no_secrets(), test_trace_collector_export(), test_v2_capabilities_registry(), test_v2_normalized_errors(), test_v2_provider_adapter_base(), test_v2_provider_readiness(), _get_gh_adapter(), test_github_repo_detail_branches(), test_github_repo_detail_commits(), test_github_repo_detail_issues(), test_github_repo_detail_prs(), test_github_repo_detail_fork_info(), test_fork_catalog_mat_canonical() … |
| `tests/test_alternating.py` | 1 | 2 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | TestAlternatingDetector, TestAlternatingE2E |
| `tests/test_app_registry.py` | 1 | 2 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | RegistryMechanicsTests, WorkstationSeedTests |
| `tests/test_approved_grant_mutations.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | MutationSensitivity |
| `tests/test_autonomous_loop.py` | 1 | 1 | 2 | 8 | 0 | 0 | 0 | 0 | 0 | LoopTests, make_graph(), cfg() |
| `tests/test_avatar.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | AvatarTests |
| `tests/test_avatar_capture.py` | 1 | 3 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | GuidedFlowTests, LifecycleTests, PhotoTests |
| `tests/test_avatar_creator.py` | 1 | 5 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | ModesTests, AppearanceTests, IndependenceTests, Modes_UXTests, HistoryTests |
| `tests/test_avatar_ui.py` | 1 | 4 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | AvatarProtocolTests, ReferenceUITests, IDEEmbeddingTests, EventUnityTests |
| `tests/test_benchmark.py` | 1 | 5 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | BenchmarkSchemaTests, BenchmarkHistoryTests, CalibrationEngineTests, HardwareRecommendationTests, TunerCalibrationRegressionTests |
| `tests/test_blender_adapter.py` | 1 | 2 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | DiscoveryTests, ExecutionTests |
| `tests/test_bridge_contract.py` | 1 | 6 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | TestRuntimeIntake, TestFinishGate, TestFallbackContract, TestRuntimePersistence, TestDefaultAgentPath, TestServiceTelemetry, _cfg() |
| `tests/test_bridge_e2e007_lifecycle_evidence.py` | 1 | 1 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | TestEvidenceFusion, _now() |
| `tests/test_bridge_e2e008_standing_loop.py` | 1 | 2 | 3 | 16 | 0 | 0 | 0 | 0 | 0 | MockAdapter, TestStandingAutonomousLoop, _good_output(), _qa_ok(), _ready_task() |
| `tests/test_bridge_loop.py` | 1 | 2 | 2 | 20 | 0 | 0 | 0 | 0 | 0 | MockAdapter, TestAutonomousLoop, _good_output(), _qa_ok() |
| `tests/test_bridge_scope.py` | 1 | 5 | 0 | 21 | 0 | 0 | 0 | 0 | 0 | TestScopeNormalization, TestEnvelopeScopeBackwardCompat, TestScopeGuardSingleOwner, TestScopeGuardEnforcement, TestBusScopeIntegration |
| `tests/test_browser.py` | 1 | 3 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | Fixture, TestBrowserReal, TestVisionHonesty |
| `tests/test_circuit_breaker.py` | 1 | 3 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | FakeClock, TestTripAndCooldown, TestProviderHealthRegistry, _breaker() |
| `tests/test_collision_oracle.py` | 1 | 2 | 1 | 16 | 0 | 0 | 0 | 0 | 0 | TestCollisionPolicy, TestOracle, _cfg() |
| `tests/test_commands_policy.py` | 1 | 3 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | TestClassification, TestProfiles, TestPermanentDeletePolicy |
| `tests/test_comms.py` | 1 | 3 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | EmailToolTests, TelephoneLifecycleTests, AdapterBackendTests, _email_registry() |
| `tests/test_compat.py` | 1 | 6 | 1 | 23 | 0 | 0 | 0 | 0 | 0 | StubAdapter, ModesTests, NegotiationTests, TranslatorTests, ProbeTests, LegacyEndToEndTests, _registry() |
| `tests/test_compute_routing.py` | 1 | 2 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | RegistryTests, RoutingTests, _registry() |
| `tests/test_compute_runtime_audit.py` | 1 | 5 | 1 | 21 | 0 | 0 | 0 | 0 | 0 | CandidateSetTests, ReconciliationTests, ForkUseCaseTests, LowBitHonestyTests, LiveAuditTests, fake_prober() |
| `tests/test_config_git.py` | 1 | 2 | 0 | 6 | 0 | 0 | 0 | 0 | 1 | TestConfigPrecedence, TestGitSafety |
| `tests/test_conversation_and_ollama_v2.py` | 1 | 9 | 0 | 64 | 0 | 0 | 0 | 0 | 1 | CapabilityGateTests, ExportIngestionTests, IncrementalSyncTests, AdapterHonestyTests, PrivacyTests, OllamaCapabilityDiscoveryTests, OllamaUnreachableTests, OllamaUnsupportedCapabilityTests, OllamaLiveInferenceTests |
| `tests/test_cost_guard_b04.py` | 1 | 5 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | TestCallerMetadataCannotBypass, TestDenyByDefault, TestNoAutomaticPaidFallback, TestOwnerAuthority, TestQuotaAndBudgets, make_engine() |
| `tests/test_cost_guard_gateway_b04.py` | 1 | 5 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | SpyAdapter, StubRoutingDecision, StubRouter, TestRejectedRequestsNeverDispatch, TestLegitimateRoutesStillWork, build_gateway(), req() |
| `tests/test_credential_broker.py` | 1 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | test_broker_creation(), test_broker_store_and_read(), test_broker_update(), test_broker_reference_lookup(), test_broker_scoped_access_read(), test_broker_metadata_only_cannot_read(), test_broker_denied_unauthorized_worker(), test_broker_audit_no_secrets(), test_broker_project_isolation(), test_broker_lock(), test_broker_rotate_revokes_old(), test_broker_destructive_ops_denied(), test_broker_status_no_secrets(), test_keeppass_adapter_discovery() |
| `tests/test_cross_process_state.py` | 1 | 3 | 4 | 16 | 0 | 0 | 0 | 0 | 0 | TestCrossProcessIdempotencyStore, TestCrossProcessCheckpoints, TestWorkspaceLockItself, _record(), _snapshot(), _hold_then_sleep(), _hold_then_die() |
| `tests/test_cura_adapter.py` | 1 | 2 | 2 | 10 | 0 | 0 | 0 | 0 | 0 | DiscoveryTests, ExecutionTests, _box_stl(), _definitions() |
| `tests/test_data_service_registry.py` | 1 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | test_registry_create_register(), test_registry_state_transitions(), test_registry_data_class_index(), test_registry_add_credential_ref(), test_registry_summary_no_secrets(), test_default_registry_all_services(), test_default_registry_states_accurate(), test_default_registry_data_classes(), test_registry_export_import(), test_registry_category_index(), test_local_file_adapter_read_write(), test_local_file_adapter_search(), test_local_file_adapter_backup_restore(), test_local_file_adapter_health(), test_adapter_registry(), test_policy_engine_credentials_broker_only(), test_policy_engine_finance_deny_by_default(), test_policy_engine_identity_no_cloud(), test_policy_engine_files_no_cloud(), test_policy_engine_custom_rule() … |
| `tests/test_dependency_contract.py` | 1 | 1 | 4 | 10 | 0 | 0 | 0 | 0 | 0 | DependencyContractTests, repo_python_files(), local_module_names(), declared_packages(), module_scope_imports() |
| `tests/test_dependency_lock.py` | 1 | 1 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | DependencyLockTests, marker_applies(), lock_pins() |
| `tests/test_desktop_e2e.py` | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | DesktopE2E, _has_browser() |
| `tests/test_deterministic_execution.py` | 1 | 4 | 1 | 19 | 0 | 0 | 0 | 0 | 0 | ModelProseBoundaryTests, PrincipalInjectionTests, DispatchDeterminismTests, VerificationEvidenceTests, _ws() |
| `tests/test_device_runtime.py` | 1 | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | DeviceRuntimeTests |
| `tests/test_distributed_tracing.py` | 1 | 6 | 0 | 31 | 0 | 0 | 0 | 0 | 0 | CanonicalPathTests, ErrorTaxonomyInSpansTests, PrivacyTests, LocalTracingTests, PropagationTests, ConcurrencyTests |
| `tests/test_dryrun_replay.py` | 1 | 2 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | TestDryRun, TestReplay, _cfg() |
| `tests/test_e2e_mat_to_genesis.py` | 1 | 1 | 3 | 1 | 0 | 0 | 0 | 0 | 2 | MatToGenesisTests, _mat_root(), _genesis_host(), _digest() |
| `tests/test_end_to_end.py` | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | TestEndToEnd, _toolchain() |
| `tests/test_environment_provisioning.py` | 1 | 7 | 0 | 25 | 0 | 0 | 0 | 0 | 0 | TestAdapters, TestGraph, TestDockerManager, TestKubernetesManager, TestPackagesConfigAutofix, TestUpdatesFirmwareDriversFeatures, TestRoutingSelfVerify |
| `tests/test_estate_reconciliation.py` | 1 | 5 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | UniqueContentClassificationTests, SafeDeleteGateTests, LiveEstateTests, ReconciliationTests, PredecessorMatrixTests |
| `tests/test_events_approval.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestEventBus, TestApprovalEvents |
| `tests/test_evidence_integrity.py` | 1 | 6 | 0 | 40 | 0 | 0 | 0 | 0 | 0 | TestIdempotencyStoreIsNotAuthority, TestRecoveryLoaderRejectsUncheckableRecords, TestProtectedPathsAtDepth, TestCheckpointLabelIsANameNotAPath, TestAtomicDurability, TestRedactionCoversEveryCredentialKey |
| `tests/test_evidence_path_separation.py` | 1 | 4 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | PathSeparationTests, RawFetchCannotDegradeResolvedTests, StatsTests, LiveEvidenceTests |
| `tests/test_execution_contract.py` | 1 | 3 | 2 | 24 | 0 | 0 | 0 | 0 | 0 | TestFailClosed, TestRealBridgeCompatibility, TestLoopDisplay, _findings(), _drive() |
| `tests/test_executor_v01.py` | 1 | 3 | 0 | 19 | 0 | 0 | 0 | 0 | 0 | TestSandbox, TestFileTools, TestShell |
| `tests/test_executor_v02.py` | 1 | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestNewFileActions |
| `tests/test_external_approvals.py` | 1 | 5 | 1 | 36 | 0 | 0 | 0 | 0 | 0 | _Harness, TestChannelIsOptIn, TestExternalApprovalOverHTTP, TestOwnerProfileHasNoDeadChannel, TestApprovedActionGrantIsNarrow, _factory() |
| `tests/test_failure_loops.py` | 1 | 2 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | TestFailureTracker, TestBridgeLoops |
| `tests/test_freecad_adapter.py` | 1 | 2 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | DiscoveryTests, ExecutionTests |
| `tests/test_genesis_avatar.py` | 1 | 7 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | TestAvatarUIMode, TestAvatarState, TestAvatarCapabilities, TestAvatarConfig, TestMockAvatarInterface, TestAvatarBinding, TestCreateAvatarBinding |
| `tests/test_genesis_avatar_live.py` | 1 | 2 | 1 | 13 | 0 | 0 | 0 | 0 | 0 | TestLiveProjection, TestLiveServiceAvatar, fresh_runtime() |
| `tests/test_genesis_bridge.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | TestGenesisContracts |
| `tests/test_genesis_bridge_binding.py` | 1 | 1 | 1 | 4 | 0 | 0 | 0 | 0 | 1 | BindingVersionPins, _genesis_root() |
| `tests/test_genesis_integration.py` | 1 | 5 | 2 | 36 | 0 | 0 | 0 | 0 | 0 | TestGenesisCognitionUnit, TestGenesisCognitionMemory, TestGenesisCognitionDepthAssessment, TestGenesisAdapterIntegration, TestGenesisFullPipeline, _findings(), _drive_adapter() |
| `tests/test_genesis_kernel.py` | 1 | 5 | 1 | 28 | 0 | 0 | 0 | 0 | 0 | TestFieldParsing, TestClientAgainstTheStub, TestClientWithoutAKernel, TestTheRealKernel, TestRuntimeBridgeMethods, make_stub_host() |
| `tests/test_genesis_observation_flow.py` | 1 | 1 | 3 | 4 | 0 | 0 | 0 | 0 | 0 | ObservationFlowTests, _rt(), _factory(), _receipt_digest() |
| `tests/test_genesis_runtime.py` | 1 | 3 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | FakeBridge, GenesisRuntimeTests, GenesisLiveRotationTests, _model_runtime_has() |
| `tests/test_genesis_seam.py` | 1 | 4 | 2 | 14 | 0 | 0 | 0 | 0 | 0 | SeamTestCase, TestTheOrganismIsReachable, TestTheOrganismObservesTheWork, TestWithoutTheOrganism, get(), post() |
| `tests/test_github_adapter_mocked.py` | 1 | 4 | 2 | 32 | 0 | 0 | 0 | 0 | 0 | GitHubAdapterAuthTests, GitHubAdapterListSourcesTests, GitHubAdapterPaginationTests, GitHubAdapterRepositoryDetailTests, _completed(), _repo_payload() |
| `tests/test_hardware_profiler.py` | 1 | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | HardwareProfilerHonestyTests, _no_tool() |
| `tests/test_hybrid_cloud_p0.py` | 1 | 0 | 29 | 0 | 0 | 0 | 0 | 0 | 0 | test_execution_target_creation(), test_execution_target_registry_register_and_lookup(), test_execution_target_registry_by_provider(), test_execution_target_registry_serialization(), test_inference_request_defaults(), test_inference_request_privacy_enforcement(), test_inference_request_validation(), test_inference_request_serialization(), test_usage_record_add(), test_provider_error_classification(), test_provider_error_normalisation(), test_routing_decision(), test_inference_event_streaming(), test_ai_gateway_paths(), test_inference_response_serialization(), test_cost_engine_free_first_strict(), test_cost_engine_forbids_paid(), test_cost_engine_unverified_fails_closed(), test_cost_engine_quota_exhausted(), test_cost_engine_budget_hard_stop() … |
| `tests/test_ide_bridge.py` | 1 | 5 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | TestTracker, FakeSession, FakeRuntime, TestSnapshot, TestLiveRoute |
| `tests/test_ide_discovery.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IDEDiscoveryTests |
| `tests/test_ide_vertical_slice.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | VerticalSliceTests |
| `tests/test_ingestion_audit.py` | 1 | 3 | 1 | 12 | 0 | 0 | 0 | 0 | 0 | TestSplitterCoverage, TestJsonExportParser, TestAuditHonesty, _tmp_txt() |
| `tests/test_intake_adversarial.py` | 1 | 3 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | TestCrossSessionApprovalIsolation, TestPrincipalIsAttributionNotAuthority, TestConcurrentIdempotentSubmit |
| `tests/test_json_registry_validation.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | TestJsonRegistryValidation |
| `tests/test_keepass_bridge.py` | 1 | 0 | 50 | 0 | 0 | 0 | 0 | 0 | 2 | interpreter(), needs_interpreter(), blank_db_template(), blank_db(), seeded_db_template(), seeded_db(), test_interpreter_discovery_finds_local_venv(), test_interpreter_discovery_honours_env_override(), test_interpreter_discovery_rejects_missing_override(), test_database_discovery_known_path_wins(), test_database_discovery_env_var(), test_database_discovery_returns_none_when_absent(), test_header_reports_valid_kdbx_container(), test_header_rejects_non_kdbx_file(), test_header_rejects_empty_file(), test_header_needs_no_password(), test_verify_with_correct_password(), test_verify_with_wrong_password_fails(), test_verify_without_password_fails(), test_wrong_password_never_appears_in_error() … |
| `tests/test_local_team_execution.py` | 1 | 8 | 2 | 41 | 0 | 0 | 0 | 0 | 1 | RealLocalTeamTests, TraceLinkageTests, ContextScopingTests, ResourcePolicyTests, ParallelBranchTests, SoloVsTeamTests, ModelReleaseTests, NoCloudClaimTests, _live(), _resident_models() |
| `tests/test_maintenance_manager.py` | 1 | 6 | 1 | 24 | 0 | 0 | 0 | 0 | 0 | TestPolicy, TestAnalyzer, TestPlanner, TestManagers, TestVerification, TestScheduleAndProjectReady, _step() |
| `tests/test_maintenance_v081.py` | 1 | 6 | 0 | 29 | 0 | 0 | 0 | 0 | 0 | ThinkControlTests, VerifiedCompletionTests, RunnerDetectionTests, SafeEditTests, LocalDirsTests, ProductVersionTests |
| `tests/test_mcp_adapter.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestNegotiation, TestDiscovery, TestBridgeBoundary |
| `tests/test_memory_cache_log.py` | 1 | 3 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | TestMemory, TestCache, TestJsonlLogging |
| `tests/test_memory_context.py` | 1 | 2 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | TestCompaction, TestBudget |
| `tests/test_messaging_fabric.py` | 1 | 8 | 2 | 28 | 0 | 0 | 0 | 0 | 0 | ChannelProfileTests, EnvelopeTests, InboundTests, RoutingTests, ConsentLedgerTests, ProviderSeamTests, CapabilityCheckTests, DeterminismTests, profile(), envelope() |
| `tests/test_migration_provenance.py` | 1 | 0 | 45 | 0 | 0 | 0 | 0 | 0 | 0 | reg(), _rec(), _verified(), _fully_migrated(), test_catalog_loads_all_350_rows(), test_catalog_has_18_categories(), test_catalog_confidence_distribution(), test_catalog_low_confidence_repos_are_the_verify_set(), test_records_from_catalog_are_all_unverified(), test_no_catalog_record_is_safe_to_delete(), test_record_ids_are_unique_and_deterministic(), test_catalog_rejects_missing_columns(), test_gate_cannot_be_skipped(), test_gate_cannot_be_skipped_to_unique_commits(), test_gate_must_follow_order(), test_gate_repeat_pass_is_idempotent(), test_unknown_gate_rejected(), test_gate_order_has_11_steps(), test_fresh_record_is_not_deletable(), test_verified_alone_is_not_deletable() … |
| `tests/test_milestones.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | TestMilestoneCheck, TestMilestoneGate |
| `tests/test_model_lifecycle.py` | 1 | 6 | 1 | 18 | 0 | 0 | 0 | 0 | 0 | FakeOllama, TestRegistrySizes, TestDiscovery, TestProfilerBenchmark, TestPlacementRouterPool, TestLifecycle, _rec() |
| `tests/test_model_lifecycle_leases.py` | 1 | 11 | 2 | 40 | 0 | 0 | 0 | 0 | 1 | FakeTransport, EphemeralReleaseTests, ChatLeaseTests, RetentionTests, SharedModelTests, FinalReleaseTests, PreexistingSafetyTests, FailurePathTests, BypassTests, HygieneTests, LiveLifecycleTests, make_provider(), _live() |
| `tests/test_model_resolution_and_think_control.py` | 1 | 5 | 1 | 18 | 0 | 0 | 0 | 0 | 0 | _StubCaps, _StubV2, RoleCandidateTests, ThinkControlTests, ModelInventoryTests, _provider() |
| `tests/test_model_router_fitness.py` | 1 | 3 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | MockModelRecord, TestModelRouterFitnessIntegration, TestModelFitnessRegistry |
| `tests/test_modes_approval.py` | 1 | 2 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | TestModes, TestApprovals, make_cfg() |
| `tests/test_multimodal_voice.py` | 1 | 3 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | MultimodalRouterTests, ProbeTests, VoicePipelineTests, _registry() |
| `tests/test_node_routing.py` | 1 | 6 | 4 | 15 | 0 | 0 | 0 | 0 | 0 | WatchDesktopTests, PolicyBlockingTests, BenchmarkAwareRoutingTests, CombinedRoutingTests, NodeRegistryLocalNodeTests, DelegatorPolicyTests, _watch(), _desktop(), _rig(), _coding_task() |
| `tests/test_node_transport.py` | 1 | 7 | 4 | 63 | 0 | 0 | 0 | 0 | 0 | PairingSecurityUnitTests, TwoProcessNetworkTests, HttpsLoopbackTests, RemoteOwnerPolicyTests, PrivacyFailClosedTests, NodeRegistryTrustedNodesTests, PolicyContextWiringTests, _launch(), _find_openssl(), _make_dev_certs(), _launch_tls() |
| `tests/test_ocr_stt_image.py` | 1 | 3 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | WindowsOcrTests, SttInterfaceTests, ImageProviderTests |
| `tests/test_ollama_bypass_guard.py` | 1 | 1 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | OllamaBypassGuardTests, _product_python_files() |
| `tests/test_openmodelica_adapter.py` | 1 | 2 | 1 | 9 | 0 | 0 | 0 | 0 | 0 | DiscoveryTests, ExecutionTests, _value_of() |
| `tests/test_oracle_conflict.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestAssertRecognition, TestEvidenceConflict, TestConflictStopsLoop |
| `tests/test_orchestrator.py` | 1 | 6 | 0 | 26 | 0 | 0 | 0 | 0 | 0 | StubAdapter, RegistryTests, SelectionTests, LifecycleTests, AdapterBoundaryTests, OpenClawAdapterTests |
| `tests/test_output_locations.py` | 1 | 3 | 0 | 12 | 0 | 0 | 0 | 0 | 2 | AreaTests, GuardTests, ResolverTests |
| `tests/test_owner_activation.py` | 1 | 4 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | TestActivation, TestAutoApprove, TestMachineScope, TestAdminAndEstop, _ws() |
| `tests/test_owner_full_control.py` | 1 | 6 | 2 | 33 | 0 | 0 | 0 | 0 | 0 | ProfileActivationTests, OrdinaryOperationsTests, ProtectedActionTests, RevocationExpiryTests, PrincipalScopeTests, WorkflowIntegrationTests, _ws(), _factory() |
| `tests/test_owner_tools.py` | 1 | 7 | 0 | 24 | 0 | 0 | 0 | 0 | 0 | LocalHTTP, TestNet, TestProc, TestInstalls, TestSysinfo, TestGitops, TestOwnerGating |
| `tests/test_owner_work_classifier.py` | 1 | 6 | 1 | 20 | 0 | 0 | 0 | 0 | 0 | FormattingOnlyTests, SubstantiveTests, NoUnclassifiedTests, RecommendationTests, ClusterTests, LanguageTests, diff() |
| `tests/test_phase1_acceptance.py` | 1 | 1 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | TestPhase1Acceptance |
| `tests/test_platform_adapters.py` | 1 | 6 | 0 | 27 | 0 | 0 | 0 | 0 | 0 | _FakeProvider, _FakePlatform, TestTaxonomy, TestResolution, TestSelectorReadinessPassport, TestSafety |
| `tests/test_policy_deny_gate.py` | 1 | 2 | 1 | 6 | 0 | 0 | 0 | 0 | 1 | PolicyDenyGateTests, MatUnavailableTests, _mat_root() |
| `tests/test_policy_hardening_codex.py` | 1 | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | CodexPolicyHardeningTests, decide() |
| `tests/test_principal_context.py` | 1 | 4 | 1 | 24 | 0 | 0 | 0 | 0 | 0 | PrincipalValidationTests, PrincipalPolicyTests, ExecutorPrincipalTests, OwnerGrantPrincipalTests, _ws() |
| `tests/test_progress_mapping.py` | 1 | 3 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | TestErrorSignatures, TestProgressTracker, TestMapping |
| `tests/test_progress_semantic.py` | 1 | 2 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | TestProgressTracker, TestSemanticLoopE2E |
| `tests/test_prompts_presets.py` | 1 | 4 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | TestPromptProfiles, TestPresetsAndFallback, TestEscalation, TestCompetence |
| `tests/test_protocol_v01.py` | 1 | 4 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | TestCanonical, TestVariants, TestModelHabits, TestValidationFailures |
| `tests/test_protocol_v02.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | TestNewActions |
| `tests/test_provider_v2_and_ingestion.py` | 1 | 6 | 0 | 48 | 0 | 0 | 0 | 0 | 0 | NormalizedErrorTaxonomyTests, CapabilityAdvertisingTests, StableRepoIdTests, ChangeDetectorTests, ClassificationTests, EstateIngestionTests |
| `tests/test_realtime.py` | 1 | 7 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | BudgetTests, JitterBufferTests, BackpressureTests, TurnCoordinatorTests, ChunkerTests, PipelineTests, SchedulerTests |
| `tests/test_recovery_privacy.py` | 1 | 4 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | TestRestartBoundary, TestSessionLifecycleRecovery, TestJournalPrivacy, TestPersistedRedaction |
| `tests/test_recycle_patch_diff.py` | 1 | 3 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | TestRecycle, TestMultiHunkPatch, TestDiffAndAtomic |
| `tests/test_reflex_layer.py` | 1 | 3 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | TestReflex, TestTriage, TestLatencyStats |
| `tests/test_registry_counts.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | RegistryCountTests |
| `tests/test_remote_desktop.py` | 1 | 3 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | TestEndpoints, TestSessions, TestVncBackend, endpoint() |
| `tests/test_repo_portability.py` | 1 | 1 | 2 | 4 | 0 | 0 | 0 | 0 | 0 | PortabilityTests, _iter_source_files(), classify() |
| `tests/test_requirement_routing_counts.py` | 1 | 4 | 2 | 34 | 0 | 0 | 0 | 0 | 0 | AggregationTests, MatcherTests, Pass2Tests, DomainEnrichmentTests, _load(), _records() |
| `tests/test_rerun_gui_genesis.py` | 1 | 3 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | TestRerunSafe, TestGuiAdapter, TestGenesisIsolation |
| `tests/test_resources.py` | 1 | 5 | 1 | 17 | 0 | 0 | 0 | 0 | 0 | PoolTests, ClassifierTests, SchedulerTests, BalancerTests, MonitorTests, _pool() |
| `tests/test_rotation_refs.py` | 1 | 4 | 0 | 18 | 0 | 0 | 0 | 0 | 0 | RotationReferenceTests, BrokerRegistrationTests, RotationStatusReportTests, NoSecretLeakTests |
| `tests/test_routing_review.py` | 1 | 4 | 1 | 17 | 0 | 0 | 0 | 0 | 0 | TestRouting, TestVerdictParsing, TestReviewerLoop, TestCallRouting, _cfg() |
| `tests/test_runtime_api.py` | 1 | 4 | 2 | 20 | 0 | 0 | 0 | 0 | 0 | TestRoots, TestSessionLifecycle, TestPersistenceRecovery, TestWorkspaceCanonicalization, _rt(), _factory() |
| `tests/test_runtime_owner.py` | 1 | 3 | 1 | 13 | 0 | 0 | 0 | 0 | 0 | TestOwnerActivationAPI, LiveOwnerService, TestOwnerService, _rt() |
| `tests/test_runtime_v05.py` | 1 | 5 | 3 | 18 | 0 | 0 | 0 | 0 | 0 | TestQuotas, TestMultiRoot, TestHumanGate, TestInventoryHistoryDiag, TestSessionEvidence, _factory(), _rt(), _model_runtime_reachable() |
| `tests/test_sandbox_adversarial.py` | 1 | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | TestAdversarial |
| `tests/test_scorecard_export.py` | 1 | 3 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | TestScorecard, TestTimelineManifest, TestExportRedaction, _tr() |
| `tests/test_secret_hygiene.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | HygieneTests |
| `tests/test_security_regression.py` | 1 | 3 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | PathTraversalTests, ToolPolicyBypassTests, AuditProtectionTests |
| `tests/test_security_v03.py` | 1 | 4 | 1 | 16 | 0 | 0 | 0 | 0 | 0 | TestInternalProtection, TestPromptInjection, TestVersioningAndDiscovery, TestIdsAndCancellation, _cfg() |
| `tests/test_service_abandoned_connections.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | TestAbandonedConnections |
| `tests/test_service_sdk.py` | 1 | 5 | 1 | 32 | 0 | 0 | 0 | 0 | 0 | LiveService, TestServiceSecurity, TestClientSDK, TestCLIUsesRuntime, TestCorsAllowlist, _factory() |
| `tests/test_service_v05.py` | 1 | 4 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | LiveService, TestSSE, TestNewEndpoints, TestContract, _factory() |
| `tests/test_session_label_workspace.py` | 1 | 1 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | TestWorkspaceSpelling, short_path() |
| `tests/test_shell_contract.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestShellContract, TestDisplaySafety, TestPrefsIsolation |
| `tests/test_shell_e2e.py` | 1 | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | TestShellMockE2E, _shell() |
| `tests/test_speech_profile.py` | 1 | 4 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | TestValidation, TestRegistry, TestHonesty, TestRouterIntegration, profile() |
| `tests/test_startup.py` | 1 | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | StartupTests |
| `tests/test_state_integrity.py` | 1 | 3 | 1 | 10 | 0 | 0 | 0 | 0 | 0 | AtomicWriteTests, CrashRecoveryTests, ConcurrentWriteTests, granted_executor() |
| `tests/test_supervised_workers.py` | 1 | 5 | 2 | 32 | 0 | 0 | 0 | 0 | 0 | TestSupervisedLifecycle, TestModelBackendWorker, TestFreeCADTaskThroughRuntime, TestCuraTaskThroughRuntime, TestOpenModelicaTaskThroughRuntime, make_input(), _model_runtime_has() |
| `tests/test_supervision.py` | 1 | 7 | 2 | 26 | 0 | 0 | 0 | 0 | 0 | TestWorkerRegistry, TestStallDetection, TestAssignment, TestHandoffReview, TestGapAnalysis, TestSuperviseCycle, TestPersistence, sup(), _handoff() |
| `tests/test_supervisor_dashboard.py` | 1 | 8 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | TestSourceFactHonesty, TestGitAdapter, TestOllamaAdapter, TestNormaliser, TestSupervisorAPI, TestRefresh, TestTeamRegistryAdapter, TestOpenCodeAdapter |
| `tests/test_supply_chain_security.py` | 1 | 5 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | FakeScanner, TestTrustMachine, TestRegistryPopularity, TestPermissionsMCP, TestUpdatesPipeline |
| `tests/test_system_adaptation.py` | 1 | 6 | 0 | 23 | 0 | 0 | 0 | 0 | 0 | TestLockedArchitecture, TestRiskLevels, TestKernelContracts, TestOptimizer, TestPassportLayerAetherius, TestNativeKernelAmendment |
| `tests/test_task_dag.py` | 1 | 5 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | TestGraph, TestCheckpointRecovery, TestRetryBudget, TestLedgerQueueWorkers, TestHandoff, _t() |
| `tests/test_taskcenter.py` | 1 | 4 | 1 | 16 | 0 | 0 | 0 | 0 | 0 | TestNestedProgress, TestCopyEditViews, TestPersistence, TestObserver, _tmp() |
| `tests/test_team_execution_fabric.py` | 1 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | test_solo_mode(), test_multi_agent_local_team(), test_multiple_workers_exchange_messages(), test_parallel_branch_execution(), test_team_without_external_apps(), test_cloud_team_architecture(), test_hybrid_team_architecture(), test_federated_team_architecture(), test_agent_to_agent_direct_message(), test_group_room_message(), test_message_provenance(), test_team_size_vs_concurrency(), test_failed_worker_replacement(), test_team_scale_up_down(), test_communication_interfaces_registered(), test_message_types_available(), test_worker_pool_local_cloud_hybrid(), test_dag_critical_path_scheduling(), test_message_bus_subscribe(), test_team_metrics_tracked() … |
| `tests/test_team_registry.py` | 1 | 9 | 0 | 46 | 0 | 0 | 0 | 0 | 0 | TeamRegistryCoreTests, TaskOwnershipTests, RaciTests, HandoffChainTests, ModelSwapTests, CareerEvidenceTests, ElasticTeamScalingTests, OptionalWorkerFailureTests, ProvenanceLayerTests |
| `tests/test_terminal.py` | 1 | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | TerminalTests |
| `tests/test_terminal_api.py` | 1 | 1 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | TerminalRouteTests, _api() |
| `tests/test_test_impact.py` | 1 | 3 | 1 | 12 | 0 | 0 | 0 | 0 | 0 | TestInputs, TestSelection, TestGraphBuilder, graph() |
| `tests/test_ubridge_capability.py` | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 1 | UBridgeCapabilityTests, _ubridge_exe() |
| `tests/test_ui_acceptance.py` | 1 | 2 | 2 | 15 | 0 | 0 | 0 | 0 | 0 | ChatWorkContinuityTests, ThreeAvatarTests, _serve(), _session_id() |
| `tests/test_untrusted_input.py` | 1 | 3 | 1 | 17 | 0 | 0 | 0 | 0 | 0 | TestFencingIsStructural, TestSmuggledActionHasNoAuthority, TestUntrustedTextIsFencedEndToEnd, _cfg() |
| `tests/test_v090_phase1.py` | 1 | 8 | 2 | 41 | 0 | 0 | 0 | 0 | 0 | TestMachineProfile, TestExecutionEnvironments, TestToolchainRegistry, TestLanguageRegistry, TestProjectDetector, TestToolSelector, TestCapabilityCache, TestCapabilityAPI, _fake_toolchain(), _write() |
| `tests/test_verification_e2e.py` | 1 | 3 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | TestMappingOracleE2E, TestMultiRootE2E, TestExportLive |
| `tests/test_versions_cleanup.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | TestStaleLabels, TestValidation, TestMigration |
| `tests/test_webhook_triggers.py` | 1 | 1 | 4 | 8 | 0 | 0 | 0 | 0 | 0 | TestIngestion, policy(), ingestor(), body(), headers() |
| `tests/test_workspace_api.py` | 1 | 2 | 2 | 13 | 0 | 0 | 0 | 0 | 0 | WorkspaceUnitTests, WorkspaceRouteTests, _get(), _post() |
| `tests/test_world_audit.py` | 1 | 4 | 1 | 16 | 0 | 0 | 0 | 0 | 0 | TestVerdicts, TestHonesty, TestValidation, TestFilesystemReader, obs() |
| `tools/adapter.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | ToolAdapter |
| `tools/artifacts.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | ArtifactRegistry |
| `tools/cat_comms.py` | 1 | 2 | 2 | 9 | 0 | 0 | 0 | 0 | 0 | EmailAdapter, TelephoneAdapter, email_records(), telephone_records() |
| `tools/cat_core.py` | 1 | 5 | 6 | 19 | 0 | 0 | 0 | 0 | 0 | _ExecAdapter, FsAdapter, ShellAdapter, CodeAdapter, TestAdapter, _rec(), fs_records(), shell_records(), code_records(), detect_test_runner(), test_records() |
| `tools/cat_data.py` | 1 | 6 | 4 | 16 | 0 | 0 | 0 | 0 | 0 | _Ctx, _TextStripper, DocumentAdapter, SpreadsheetAdapter, PresentationAdapter, ArchiveAdapter, document_records(), spreadsheet_records(), presentation_records(), archive_records() |
| `tools/cat_knowledge.py` | 1 | 11 | 11 | 23 | 0 | 0 | 0 | 0 | 0 | ChemistryAdapter, MaterialsAdapter, CitationAdapter, LinkAdapter, SearchAdapter, KnowledgeAdapter, MemoryAdapter, CacheAdapter, ContextAdapter, AgentAdapter, ModelAdapter, chemistry_records(), materials_records(), citation_records(), link_records(), search_records(), knowledge_records(), memory_records(), cache_records(), context_records() … |
| `tools/cat_media.py` | 1 | 8 | 8 | 25 | 0 | 0 | 0 | 0 | 0 | VisionAdapter, ImageAdapter, VideoAdapter, AudioAdapter, SpeechAdapter, SttDirectoryAdapter, PredictiveAdapter, ComputerAdapter, vision_records(), image_records(), video_records(), audio_records(), speech_records(), predictive_records(), computer_records(), ide_records() |
| `tools/cat_nodes.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | node_records() |
| `tools/cat_science.py` | 1 | 4 | 5 | 11 | 0 | 0 | 0 | 0 | 0 | DataAdapter, DatabaseAdapter, AnalyticsAdapter, ScienceAdapter, data_records(), database_records(), analytics_records(), science_records() |
| `tools/cat_sys.py` | 1 | 7 | 7 | 32 | 0 | 0 | 0 | 0 | 0 | GitAdapter, GithubAdapter, HttpAdapter, BrowserAdapter, ProcAdapter, PackageAdapter, SystemAdapter, git_records(), github_records(), http_records(), browser_records(), proc_records(), package_records(), system_records() |
| `tools/metrics.py` | 1 | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | ToolMetrics |
| `tools/phase4_adapter.py` | 1 | 1 | 10 | 6 | 0 | 0 | 0 | 0 | 0 | Phase4Adapter, _arg_fingerprint(), _validate_execution_id(), _validate(), register_phase4_tools(), phase4_tool_records(), _sanitize_timeout(), _safe_audit(), execute_phase4_tool(), phase4_records(), ensure_phase4_registered() |
| `tools/registry.py` | 1 | 2 | 0 | 13 | 0 | 0 | 0 | 0 | 0 | ToolRecord, ToolRegistry |
| `tools/router.py` | 1 | 2 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | RouterError, ToolRouter |
| `tools/tool_audit.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | collect_records(), verified_tool_ids(), classify(), audit(), main() |
| `tools/toolkit.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | negotiate(), short_schemas() |
| `ui/app.js` | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |  |
| `ui/assets` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | box_geometry(), main() |
| `ui/avatar-three.js` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | createThreeRenderer |
| `ui/avatar.js` | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |  |
| `ui/utils` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | deepCloneAttribute, deinterleaveAttribute, deinterleaveGeometry |
| `ui/vendor` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `voice/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `voice/pipeline.py` | 1 | 3 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | VoiceTurn, VoiceSession, VoicePipeline |
| `voice/realtime.py` | 1 | 9 | 1 | 25 | 0 | 0 | 0 | 0 | 0 | LatencyBudget, JitterBuffer, BackpressureController, TurnCoordinator, StreamCoordinator, RealtimeSession, RealtimeScheduler, TurnEvidence, RealtimePipeline, chunk_phrases() |

### Settings / configuration / schemas / policies (2)

`build.yaml`, `pyproject.toml`

### Plugins / extensions / adapters / connectors / skills / providers (79)

`AGENT_BRIDGE_HUMAN_TEST_REPORT.md`, `agent/__init__.py`, `agent/agent_core.py`, `agent/agent_loop.py`, `agent/agent_session.py`, `agent/default_agent.py`, `agent_router.py`, `agents/__init__.py`, `agents/descriptor.py`, `agents/discovery.py`, `agents/protocol.py`, `agents/registry.py`, `agents/router.py`, `blender_adapter.py`, `compute/agent_message.py`, `compute/agent_message_bus.py`, `compute/ollama_provider_v2.py`, `compute/provider_adapters.py`, `compute/providers.py`, `compute/worker_bridge_adapters.py`, `cura_adapter.py`, `data_fabric/data_service_adapter.py`, `docs/MCP_ADAPTER_BOUNDARY.md`, `docs/PROVIDER_LIFECYCLE_VERIFICATION_REPORT.md`, `docs/REMOTE_DESKTOP_ADAPTER.md`, `docs/WEBHOOK_TRIGGERS.md`, `docs/architecture/IMAGE_PROVIDER_ARCHITECTURE.md`, `docs/architecture/TELEPHONY_AGENT.md`, `docs/architecture/VOICE_AGENT.md`, `docs/contracts/GENESIS_AGENT_BRIDGE_v1.md`, `freecad_adapter.py`, `knowledge_fabric/conversation_adapters.py`, `knowledge_fabric/github_adapter.py`, `knowledge_fabric/source_adapter.py`, `mcp_adapter.py`, `models/provider_adapter.py`, `models/provider_adapter_v2.py`, `models/provider_registry.py`, `models/providers/__init__.py`, `models/providers/anthropic_provider.py`, `models/providers/copilot_provider.py`, `models/providers/deepseek_provider.py`, `models/providers/gemini_provider.py`, `models/providers/kimi_provider.py`, `models/providers/llama_cpp_provider.py`, `models/providers/lm_studio_provider.py`, `models/providers/ollama_provider.py`, `models/providers/openai_compatible_provider.py`, `models/providers/openai_provider.py`, `multimodal/image_providers.py`, `openmodelica_adapter.py`, `platform_adapters.py`, `providers.py`, `reference_agent_shell/__init__.py`, `reference_agent_shell/mock_runtime.py`, `reference_agent_shell/prefs.py`, `reference_agent_shell/shell.py`, `reference_agent_shell/views.py`, `reports/v0.8/LOCAL_PROVIDER_DISCOVERY.json`, `scripts/run_default_agent_autonomy.py`, `security/vault_adapters.py`, `skills/aetherius-orchestrator/SKILL.md`, `tests/test_agent_bridge.py`, `tests/test_agent_build.py`, `tests/test_agent_discovery.py`, `tests/test_blender_adapter.py`, `tests/test_cura_adapter.py`, `tests/test_freecad_adapter.py`, `tests/test_github_adapter_mocked.py`, `tests/test_mcp_adapter.py`, `tests/test_openmodelica_adapter.py`, `tests/test_platform_adapters.py`, `tests/test_provider_v2_and_ingestion.py`, `tests/test_webhook_triggers.py`, `tools/adapter.py`, `tools/phase4_adapter.py`, `ui/vendor/three.module.js`, `webhook_triggers.py`, `worker_adapters.py`

### Workflows / deployment (1)

`.github/workflows/ci.yml`

### Complete top-level folder inventory (36 roots)

`(root files)` (204), `tests` (174), `docs` (139), `reports` (35), `migration` (29), `compute` (28), `models` (28), `scripts` (26), `tools` (17), `knowledge_fabric` (10), `nodes` (10), `ui` (10), `multimodal` (7), `resources` (7), `agents` (6), `ides` (6), `prompts` (6), `agent` (5), `benchmarks` (5), `compat` (5), `device` (5), `reference_agent_shell` (5), `avatar` (4), `data_fabric` (4), `delegation_test_fixtures` (4), `examples` (4), `security` (4), `comms` (3), `voice` (3), `config` (2), `registry` (2), `runtimes` (2), `.github` (1), `.opencode` (1), `skills` (1), `verification` (1)


## MAT

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `book/archive` | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/book.js` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/gen3d.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/generate-assets.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/generate-schematics.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/modules` | 7 | 0 | 0 | 0 | 38 | 0 | 0 | 0 | 0 | normalizeScene, initAtlas, storage, validateTerminology, projectTerminology, glossaryLookup, normalizeTerm, savePosition, getPosition, addToHistory, getHistory, getLastChapter, clearHistory, addBookmark, removeBookmark, getBookmarks, isBookmarked, addNote, updateNote, deleteNote … |
| `book/reader-core.mjs` | 1 | 0 | 0 | 0 | 17 | 0 | 0 | 0 | 0 | parseRoute, safeUrl, resolveDocument, recordOf, evidenceLane, readingSource, headingText, slug, renderDocument, searchDocuments, snippet, esc, HOW_TO_OLD, HOW_TO_NEW, canonicalId, route, laneLabels |
| `book/sw.js` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `book/vendor` | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/advanced-domains.mjs` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | substantive, domains, nullTokens |
| `scripts/ame2020.mjs` | 1 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | ameNumber, parseAmeMass, parseAmeReactions, joinAmeTables, massSnapshot, reactionSnapshot, reaction2Snapshot, reaction1Keys, reaction2Keys, metricKeys |
| `scripts/audit-project-feed.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/baseline-record.mjs` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | properties, baselineTable, enrichBaselineChapter, identitySVG, propertyKeys |
| `scripts/build-frequency-reference-index.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/build-glossary.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | glossaryMarkdown, buildGlossary |
| `scripts/build-private-intake-index.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/build-russell-source-table.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/build-source-navigation.mjs` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | navigationFiles, documentLink, buildSourceNavigation, compactSourceNavigation, checkSourceNavigation, sourceNavigationGuide |
| `scripts/build-water-geometry-chart.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/chat-reconciliation.mjs` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | inspectCapturedPage, validateReconciliationContinuation, validateReconciliationReceipt |
| `scripts/chatgpt-export.mjs` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | parseChatgptExport, messageText, inspectConversation, projectPatterns, sha256 |
| `scripts/claims.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | claimIdFor, validateClaim, ClaimRegistry, EPISTEMIC_STATUSES |
| `scripts/decay-metrics.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | decayMetrics |
| `scripts/energy-equivalents.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | energyEquivalents |
| `scripts/epistemic-graph.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | validateRelation, EpistemicGraph, RELATION_TYPES, AUTHORABLE_RELATIONS |
| `scripts/extract-nist-thermochemistry.py` | 1 | 1 | 8 | 4 | 0 | 0 | 0 | 0 | 0 | Tables, elemental_formula_atoms(), index_cell(), parse(), number(), publisher_temperature_resolution(), retain(), accession(), build() |
| `scripts/extract-rife-pdf-corpus.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/extract-russell-column-cells.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/frequency-comparison.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | assessFrequencyOperation, auditFrequencyReferences |
| `scripts/hydrogen-balmer.mjs` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | parseHydrogenBalmer, hydrogenStrong, hydrogenPersistent, balmerData, balmerChart |
| `scripts/identifier-references.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | matIdentifiers, childReferenceStatus |
| `scripts/import-spooky2-reference.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/intake-lib.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | extractIntake, validIntakePath, sha256, normalizeText |
| `scripts/intake-review-preservation.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | replaceNuclearReviewNote, flushLegacyIntakeWrites |
| `scripts/lib.mjs` | 1 | 0 | 0 | 0 | 17 | 0 | 0 | 0 | 0 | issue, warn, summary, validateSchema, loadYaml, walkFiles, recordDirs, frontMatter, root, R, exists, MAT_ID, MAT_ID_OR_PARENT, MAT_PARENT, SRC_CANON, SRC_ALIAS, RESERVED |
| `scripts/mat-atomic.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | loadNeutralHydrogen, atomicOwnerPath, atomicBindingPath, atomicSourcePaths |
| `scripts/mat-chart-projection.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | buildChartProjection, chartInputs |
| `scripts/mat-composition.mjs` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | validateComposition, convertComposition, adjustComposition |
| `scripts/mat-material.mjs` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | projectMaterial, loadMaterialExample, materialOwnerPath |
| `scripts/mat-query-service.mjs` | 1 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | evidenceClass, findRecord, search, readProperty, query, startServer, SERVICE_VERSION |
| `scripts/mat-reading.mjs` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | resolvePointer, projectReading, loadReading, loadReadingComparison, checkFrequencyPeriod |
| `scripts/mat-universal-object.mjs` | 1 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | canonicalIdentity, loadOwner, projectObject, validateObject, buildUniversalObjects, verifyOwner, universalSchema, hash |
| `scripts/material-visuals.mjs` | 1 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 1 | compileMaterialVisualData, renderMaterialTable, renderMaterialSupplement, materialVisualInputs, preflightMaterialVisualOutputs, checkMaterialVisuals, buildMaterialVisuals, materialVisualPaths |
| `scripts/nist-ionisation.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | csvFields, parseIonisation |
| `scripts/nubase.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | evaluatedNumber, parseNubase |
| `scripts/plot-ame2020.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/plot-hydrogen-balmer.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/plot-ionisation.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/plot-material-visuals.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | save_figure(), composition(), preparation() |
| `scripts/plot-thermochemistry.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | parse_elements(), digest(), asset_slots(), item_paths(), validate_plot_series(), prepare_plot_plan(), merge_receipts(), render_chart(), plot_thermochemistry() |
| `scripts/preserve-archive-bytes.ps1` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | foreach() |
| `scripts/preserve-frequency-sources.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/proposed-elements.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | systematicElement, proposedScope |
| `scripts/publication-citations.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | publicationCitations |
| `scripts/publication-reference-code.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | copyTemperatureReferenceCode, temperatureReferenceCodePaths |
| `scripts/reference-metrics.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | compareQuantity |
| `scripts/remove-verified-archive-duplicates.ps1` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | param(), foreach() |
| `scripts/scientific-catalogue-intake.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | privateIntakePath, abstractCatalogue |
| `scripts/source-references.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | sourceReferences |
| `scripts/state-flow-lib.mjs` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | schemaItems, metricAvailability, normaliseMetric |
| `scripts/sync-thermochemistry.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | elementalFormulaAtoms, syncThermochemistry |
| `scripts/tests` | 2 | 2 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | ExtractionTests, ScopedPlotTests |
| `scripts/thermochemistry-context.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | loadThermochemistryContext, validateThermochemistryReviewNotes, resolveThermochemistryAssetSlots, validateThermochemistryContext |
| `scripts/thermochemistry-publisher-temperature.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | resolvePublisherCalculationTemperature, effectivePublisherTemperatureReviewNotes, validatePublisherTemperatureReviewNotes, publisherTemperatureBasis |
| `scripts/thermochemistry-selection.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | parseThermochemistryArgs, selectThermochemistryOwners |
| `scripts/thermochemistry.mjs` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | shomate, fitSamples |
| `scripts/validate-assets.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/validate-chart-projection.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | validateChartProjection |
| `scripts/validate-elements.mjs` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | validateCatalog |
| `scripts/validate-records.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/validate-relationships.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/validate-sources.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/water-geometry.mjs` | 1 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | parseWaterGeometry, constructWater, snapshot, dataPath |
| `studio/playwright.config.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | defineConfig |
| `studio/playwright.reader.config.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | defineConfig |
| `studio/src` | 23 | 0 | 0 | 0 | 64 | 0 | 24 | 0 | 0 | periodicPosition, App, download, htmlDraft, exportHTML, epubBytes, exportEPUB, safeChartPath, safeChartSourceUrl, parseChartProjection, chartValue, ElementChartFamily, ChartFamily, ChartSource, RecordChart, MaterialChart, ChartRecord, ChartProjection, messages, prepareInlinePanels … |
| `studio/vite.config.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | defineConfig |

### Settings / configuration / schemas / policies (4)

`book/manifest.webmanifest`, `build.yaml`, `package.json`, `studio/package.json`

### Plugins / extensions / adapters / connectors / skills / providers (9)

`AGENTS.md`, `book/modules/atlas.mjs`, `book/modules/charts.mjs`, `book/modules/glossary.mjs`, `book/modules/reading-memory.mjs`, `book/modules/scene-data.mjs`, `book/modules/search.mjs`, `book/modules/storage.mjs`, `book/vendor/three.module.js`

### Workflows / deployment (1)

`.github/workflows/validate.yml`

### Complete top-level folder inventory (15 roots)

`records` (5229), `data` (1467), `scripts` (186), `docs` (123), `book` (107), `studio` (51), `archive` (50), `(root files)` (16), `downloadfiles` (15), `templates` (7), `assets` (5), `dist` (3), `registry` (2), `.github` (1), `output` (1)


## CryptoMonopoly

### Settings / configuration / schemas / policies (0)



### Plugins / extensions / adapters / connectors / skills / providers (0)



### Workflows / deployment (0)



### Complete top-level folder inventory (1 roots)

`(root files)` (2)


## Genesis-Model

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `genesis_model/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `genesis_model/advanced_sim.py` | 1 | 4 | 1 | 21 | 0 | 0 | 0 | 0 | 0 | LIFConnectome, NeuromorphicSTDP, SuperfluidLightField, VirtualNanoSwarm, _finite_float() |
| `genesis_model/aetherius_bridge.py` | 1 | 2 | 3 | 5 | 0 | 0 | 0 | 0 | 0 | AetheriusBackend, AgentBridgeToolExecutor, _chat(), _ab_handler_factory(), register_agent_bridge_tools() |
| `genesis_model/agent.py` | 1 | 6 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | Backend, GenesisModelBackend, ScriptedBackend, AgentEvent, AgentResult, GenesisAgent, _result_payload() |
| `genesis_model/agent_approval.py` | 1 | 4 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | AgentIdentity, ApprovalRequest, ApprovalToken, AgentApprovalHook |
| `genesis_model/checkpoint.py` | 1 | 1 | 6 | 1 | 0 | 0 | 0 | 0 | 0 | CheckpointMeta, corpus_digest(), save_checkpoint(), load_checkpoint(), load_optimizer_state(), inspect_checkpoint(), write_manifest() |
| `genesis_model/cli.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | build_parser(), _run_doctor(), _run_chat(), main() |
| `genesis_model/communication_bridge.py` | 1 | 13 | 7 | 22 | 0 | 0 | 0 | 0 | 0 | EnvelopeError, GobbleSpecMissing, ATSMAdapter, MCPAdapter, A2AAdapter, FIPAACLAdapter, KQMLAdapter, AgentSpeakAdapter, GobbleAdapter, PolicyDecision, DefaultPolicyGate, AuditEvent, LoopbackBus, canonical_json(), content_hash(), _new_id(), make_envelope(), validate_envelope(), default_adapters(), describe_languages() … |
| `genesis_model/config.py` | 1 | 2 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | VisionConfig, ModelConfig, estimate_parameters() |
| `genesis_model/coordination.py` | 1 | 5 | 2 | 9 | 0 | 0 | 0 | 0 | 0 | AgentCard, SpecialistRegistry, TaskAuction, Consensus, ArbitrationResult, detect_deadlock(), arbitrate_conflict() |
| `genesis_model/corpus.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | expand_paths(), iter_documents(), _record_text(), sha256_file(), document_sample(), corpus_manifest() |
| `genesis_model/data.py` | 1 | 6 | 6 | 15 | 0 | 0 | 0 | 0 | 0 | PackedTextDataset, MemmapTokenDataset, ChatSFTDataset, ShapeSample, SyntheticShapes, MultimodalCaptionDataset, tokenize_to_shard(), make_shape_image(), collate_text(), collate_multimodal(), read_jsonl(), write_jsonl() |
| `genesis_model/eval.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | EvalReport, perplexity(), tool_format_accuracy(), decode_throughput(), run_evaluation() |
| `genesis_model/generate.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | generate_text(), stream_text() |
| `genesis_model/hive_knowledge.py` | 1 | 1 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | KnowledgeGraphStore, stable_node_id(), stable_edge_id() |
| `genesis_model/hybrid_memory.py` | 1 | 2 | 4 | 7 | 0 | 0 | 0 | 0 | 0 | MemoryRecord, HybridGraphMemory, tokenize(), embed(), cosine(), lexical_overlap() |
| `genesis_model/identity.py` | 1 | 3 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | IdentityVersion, IdentityError, PersistentIdentity, canonical(), sha256_hex() |
| `genesis_model/lowbit_codec.py` | 1 | 5 | 6 | 10 | 0 | 0 | 0 | 0 | 0 | TernaryCodec, BinaryCodec, FourBitCodec, PatternStats, PatternCodec, _header(), _block_bytes_for_trits(), _pack_nibbles(), _unpack_nibbles(), measured_bits_per_weight(), benchmark_synthetic() |
| `genesis_model/lowbit_layers.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | _values(), ternary_absmean_scale(), quantize_ternary(), dequantize_ternary(), quantize_binary(), quantize_four_bit(), dequantize_symmetric(), ste_forward(), packed_size(), quantisation_error() |
| `genesis_model/memory_layers.py` | 1 | 3 | 2 | 16 | 0 | 0 | 0 | 0 | 0 | MemoryError, MemoryItem, LayeredMemoryStore, _now(), _sha() |
| `genesis_model/metacognition.py` | 1 | 2 | 5 | 4 | 0 | 0 | 0 | 0 | 0 | Reflection, ReflectionLog, brier_score(), expected_calibration_error(), should_abstain(), select_active_learning(), detect_contradictions() |
| `genesis_model/model.py` | 1 | 7 | 3 | 20 | 0 | 0 | 0 | 0 | 0 | RMSNorm, KVCache, Attention, SwiGLU, Block, VisionEncoder, GenesisModel, build_rope(), rotate_half(), apply_rope() |
| `genesis_model/organism_sim.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | OrganismState, DigitalOrganism |
| `genesis_model/platform_services.py` | 1 | 11 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | ServiceError, PermissionGate, StorageService, EventBus, SearchService, LedgerEntry, PracticePayments, NotificationService, SchedulingService, MarketplaceService, PlatformServices |
| `genesis_model/server.py` | 1 | 1 | 2 | 3 | 0 | 0 | 0 | 0 | 2 | GenesisRuntime, make_handler(), serve() |
| `genesis_model/tokenizer.py` | 1 | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | Tokenizer, _merge_doc() |
| `genesis_model/tools.py` | 1 | 6 | 13 | 11 | 0 | 0 | 0 | 0 | 0 | ToolError, ToolCall, ToolResult, ToolContext, ToolSpec, ToolRegistry, _validate_arguments(), _safe_eval(), calculator(), list_dir(), read_file(), write_file(), search_files(), now(), http_get(), default_registry(), parse_tool_calls(), _parse_call_json(), render_tool_result() |
| `genesis_model/train.py` | 1 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | TrainConfig, _resolve_device(), _move_optimizer_state(), _lr_at(), _build_tokenizer(), train(), _save(), _cycle(), demo_sft_records() |
| `genesis_model/world_sim.py` | 1 | 2 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | WorldState, PersistentWorld |
| `scripts/eval_heldout.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sha256_file(), training_plan(), overlap_report(), main() |
| `scripts/extend_context.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/fetch_gutenberg.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | sha256(), fetch(), parse_metadata(), clean_text(), make_record(), main() |
| `scripts/gen_sft_corpus.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | rec(), calc(), listdir(), readfile(), writefile(), searchfiles(), now_fn(), httpget(), build(), main() |
| `scripts/index_master_prompt.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/local_train.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _corpus_digest(), _learning_rate(), main() |
| `scripts/prepare_master_subset.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/sft_tool.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/smoke_test.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/tokenize_corpus.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/train_preset.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/validate_sft.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | realistic_tool_check(), main() |
| `tests/conftest.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `tests/test_advanced_sim.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | AdvancedSimTests |
| `tests/test_agent.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | test_agent_executes_one_tool_then_answers(), test_agent_stops_at_max_steps(), test_agent_reports_tool_error_to_model() |
| `tests/test_agent_approval.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | AgentApprovalTests |
| `tests/test_communication_bridge.py` | 1 | 3 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | EnvelopeTests, AdapterTests, LoopbackBusTests |
| `tests/test_coordination.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | CoordinationTests |
| `tests/test_data.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | test_packed_text_blocks_are_shifted(), test_memmap_shard_roundtrip(), test_memmap_rejects_out_of_range() |
| `tests/test_heldout_overlap.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | sha256(), test_no_heldout_file_is_in_the_training_plan(), test_the_plan_names_every_excluded_heldout_file() |
| `tests/test_hive_knowledge.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HiveKnowledgeTests |
| `tests/test_hybrid_memory.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | HybridMemoryTests |
| `tests/test_identity.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | IdentityTests |
| `tests/test_local.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | test_local_presets_fit_a_4gb_card(), test_corpus_discovery_and_sample(), test_resume_continues_step_and_token_counts(), test_time_limit_keeps_a_checkpoint() |
| `tests/test_lowbit_codec.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | LowBitCodecTests |
| `tests/test_lowbit_layers.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | LowBitLayerTests |
| `tests/test_memory_layers.py` | 1 | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | MemoryLayerTests |
| `tests/test_metacognition.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | MetacognitionTests |
| `tests/test_model.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | tiny_config(), test_forward_shapes_and_loss(), test_vision_prefix(), test_gradients_reach_vision_patch_embedding(), test_kv_cache_matches_full_forward(), test_generate_extends_sequence(), test_generate_top_p_sampling_stays_in_vocab() |
| `tests/test_organism_sim.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | OrganismTests |
| `tests/test_platform_services.py` | 1 | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | PlatformServiceTests |
| `tests/test_tokenizer.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | test_round_trip_multilingual(), test_special_tokens_round_trip(), test_save_load(), test_chat_template_contains_roles(), test_rejects_bad_vocab(), _naive_encode_bytes(), test_fast_encoder_matches_the_merge_rule() |
| `tests/test_tools.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | test_calculator_and_injection_rejected(), test_path_escape_denied(), test_write_requires_approval(), test_schema_validation(), test_parse_native_and_fenced(), test_parse_rejects_malformed() |
| `tests/test_training.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | test_training_reduces_loss_and_reloads(), test_training_from_memmap_shard() |
| `tests/test_world_sim.py` | 1 | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | WorldTests |

### Settings / configuration / schemas / policies (1)

`pyproject.toml`

### Plugins / extensions / adapters / connectors / skills / providers (6)

`tests/test_agent.py`, `tests/test_agent_approval.py`, `docs/AGENT-COMMUNICATION-BRIDGE.md`, `docs/FOUNDATION-MODULES.md`, `genesis_model/agent.py`, `genesis_model/agent_approval.py`

### Workflows / deployment (1)

`.github/workflows/ci.yml`

### Complete top-level folder inventory (11 roots)

`docs` (50), `genesis_model` (30), `tests` (23), `scripts` (13), `(root files)` (11), `configs` (3), `data` (3), `reports` (3), `.github` (1), `registry` (1), `resources` (1)


## IDE-Workspace

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `references/vibe-prototype` | 32 | 0 | 0 | 0 | 85 | 2 | 43 | 0 | 1 | defineConfig, App, ViewMode, ThemeType, SurfaceTab, RightSurfaceTab, CommitItem, GitFileChange, PlanStep, CodeChip, ChatMessage, ProjectSession, FileItem, TaskItem, TeamAgent, TerminalLine, KeybindingCategory, KeybindingItem, TerminalPaletteId, TerminalPalette … |
| `workspace/Inventory` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | Item(), Item |
| `workspace/app` | 69 | 0 | 0 | 0 | 406 | 0 | 78 | 0 | 1 | defineConfig, App, DetachedView, parseInspectionSessions, parseInspectionEvents, fetchInspectionSessions, fetchInspectionEvents, InspectionSession, InspectionEvent, InspectionResult, WorkspaceMode, ThemeId, ShellStatus, bridgeBase, fetchBridgeStatus, checkVersionCompatibility, createTerminalSession, execTerminal, fetchTerminalSession, cancelTerminal … |
| `workspace/integration` | 10 | 24 | 22 | 94 | 0 | 0 | 0 | 0 | 0 | BridgeService, _injected_launcher(), ProposalAdapterError, canonical_parameters_digest(), _find_banned_keys(), _check_id(), adapt_proposal(), BridgeConfig, _load_dotenv(), IdeBridgeClient, _load_sdk(), LiveLoopbackTests, _default_bridge_root(), _free_port(), VerticalSliceBase, TestApprovedVerticalSlice, TestDeniedVerticalSlice, TestUnansweredVerticalSlice, TestCancelledVerticalSlice, _bridge_sys_path() … |
| `workspace/src` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `workspace/test.cpp` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `workspace/test_bridge_fix.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `workspace/toolchain_check.ps1` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | foreach() |
| `workspace/toolchain_detect.ps1` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | foreach() |

### Settings / configuration / schemas / policies (3)

`build.yaml`, `references/vibe-prototype/aetherius-ide/package.json`, `workspace/app/package.json`

### Plugins / extensions / adapters / connectors / skills / providers (6)

`references/vibe-prototype/aetherius-ide/src/components/AgentSidePanel.tsx`, `workspace/step5_default_agent.py`, `workspace/step4_provider.py`, `workspace/integration/proposal_adapter.py`, `workspace/integration/tests/test_proposal_adapter_mutations.py`, `workspace/integration/tests/test_proposal_adapter.py`

### Workflows / deployment (2)

`.github/workflows/pages.yml`, `.github/workflows/ci.yml`

### Complete top-level folder inventory (5 roots)

`workspace` (158), `references` (61), `docs` (40), `(root files)` (28), `.github` (2)


## Pi-Agent

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | sha() |
| `extensions/aetherius_app.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/harness_bridge.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/mission.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/receipts.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/repo_batch.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/repo_sync.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | function |
| `extensions/research_tool.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | function |
| `extensions/subagents.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 3 | function |
| `harness/__init__.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `harness/agent_bridge.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `harness/agent_bridge_integration.py` | 1 | 4 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | IntegrationError, SkillClearanceError, SkillClearance, AuthoritativeToolExecutor |
| `harness/agent_bridge_tools.py` | 1 | 2 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | ToolBridgeError, EngineeringToolBridge |
| `harness/agent_runtime.py` | 1 | 4 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | AgentRuntimeError, GuardrailError, MessageBus, AgentRuntime, check_guardrails(), evaluate_runtime() |
| `harness/approvals.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | ApprovalError, Approvals |
| `harness/assess.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), redact(), _safe_files(), tree_digest(), assess(), to_markdown(), write_report() |
| `harness/audit_chain.py` | 1 | 2 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | AuditChainError, AuditChain, _now(), _canonical(), _digest() |
| `harness/auto_delivery.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | generate_from_crosswalk() |
| `harness/benchmark.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _read(), _score_dimension(), evaluate(), render_markdown() |
| `harness/bounded_delivery.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), select_next(), run_package() |
| `harness/budgets.py` | 1 | 2 | 2 | 29 | 0 | 0 | 0 | 0 | 1 | BudgetError, BudgetService, _now(), default_budget() |
| `harness/changes.py` | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | ChangeError, _now(), _sha_bytes(), _sha_file(), _canonical(), proposal_digest(), _snapshot_map(), build_change_proposal(), write_change_proposal(), write_completion_report(), verify_change_proposal(), _publication_resource(), request_publication_approval(), authorise_publication(), publish_change_proposal() |
| `harness/cli.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | main() |
| `harness/compute_reference.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | decode_binary(), encode_binary(), decode(), encode(), ternary_logic(), execute() |
| `harness/continuous_controller.py` | 1 | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | ContinuousController |
| `harness/craft.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _criteria(), plan_from_spec() |
| `harness/cross_repo_programme.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | _hash_ok(), _registry_paths(), load_authorized_repositories(), load_authoritative_requirement_ids(), _safe_rel_path(), _verify_remote(), _verify_artifacts(), _verify_ci(), _verify_dependencies(), _verify_stage_evidence(), validate_publication_report() |
| `harness/crosswalk.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _rec(), merge(), verify() |
| `harness/dashboard.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | _count_ids(), registry_stats(), task_stats(), workflow_view(), worker_view(), snapshot(), _run_gates(), project_view(), render_html(), generate() |
| `harness/datamanifest.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | validate_manifest(), validate_all(), score_gate() |
| `harness/decision.py` | 1 | 1 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | DecisionError, _get(), _check(), evaluate(), run(), _score_rules(), evaluate_laya() |
| `harness/demo_project.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _write(), make_demo_project(), make_expenses_project() |
| `harness/engineering_tools.py` | 1 | 3 | 2 | 12 | 0 | 0 | 0 | 0 | 0 | TrustedTestPolicy, ToolError, WorkspaceTools, _sha256_file(), run_unittest_inprocess() |
| `harness/evalharness.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | bits_per_byte(), perplexity(), accuracy(), gated_benchmark(), heldout_report() |
| `harness/evidence.py` | 1 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | EvidenceError, EvidenceBindingError, _now(), sha256_file(), _norm_hash(), make_record(), verify_record(), verify_manifest(), verify_completion() |
| `harness/evidence_paths.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | confined_file(), _python_declarations(), implementation_reference_valid(), test_reference_valid() |
| `harness/execution_adapters.py` | 1 | 3 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | ExecutorBlocked, PiHostExecutor, IndependentVerifier |
| `harness/github_publication_resolver.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 1 | GitHubResolutionError, GitHubResolver |
| `harness/ide.py` | 1 | 1 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | IDEView, _is_private(), _contains_sensitive() |
| `harness/identity.py` | 1 | 2 | 9 | 17 | 0 | 0 | 0 | 0 | 0 | IdentityError, IdentityStore, _inv(), _add(), _mul(), _on_curve(), canonical(), action_digest(), public_key_xy(), _der_sig(), verify_signature() |
| `harness/iface.py` | 1 | 1 | 86 | 0 | 0 | 0 | 0 | 0 | 2 | InterfaceError, capabilities(), _approved(), _ctx(), dispatch(), _describe(), _proj_reg(), _op_proj_seed(), _op_proj_register(), _op_proj_list(), _op_proj_get(), _op_proj_select(), _op_proj_selected(), _op_task_create(), _op_task_start(), _op_proj_search(), _op_proj_update(), _op_proj_export(), _op_proj_import(), _op_assess() … |
| `harness/integration_tests` | 1 | 1 | 1 | 3 | 0 | 0 | 0 | 0 | 0 | TestGeneratedRequirementPackageArtifacts, strict_integration_enabled() |
| `harness/jarvis.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | parse(), handle(), cli() |
| `harness/kbindex.py` | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | KBError, _connect(), _title(), build(), search(), stats() |
| `harness/live.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | _default_fetch(), collect() |
| `harness/llm.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | LLMError, authorised_go_models(), _opener(), chat(), route_and_call() |
| `harness/lowbit.py` | 1 | 2 | 15 | 3 | 0 | 0 | 0 | 0 | 0 | RouteDecision, PrecisionRouter, _mask(), popcount(), pack_bits(), unpack_bits(), pack_binary_signs(), _bad_sign(), unpack_binary_signs(), pack_ternary(), unpack_ternary(), binary_dot(), binary_gemv(), ternary_dot(), ternary_gemv(), quantize_binary_row(), quantize_ternary_row() |
| `harness/mcp.py` | 1 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | MCPError, validate_message(), tool_descriptors_from_mcp(), build_plugin_manifest(), validate_tool_call(), capabilities() |
| `harness/mcp_client.py` | 1 | 2 | 1 | 7 | 0 | 0 | 0 | 0 | 0 | MCPClientError, MCPHttpClient, _redact() |
| `harness/memory.py` | 1 | 2 | 2 | 7 | 0 | 0 | 0 | 0 | 0 | MemoryError, MemoryStore, embed_text(), cosine() |
| `harness/observability.py` | 1 | 2 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | ObservabilityError, Tracer |
| `harness/openrouter.py` | 1 | 1 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | OpenRouterError, build_request(), urllib_post(), parse_response(), call_with_gate() |
| `harness/pagination.py` | 1 | 2 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | PaginationError, Paginator, _default_key() |
| `harness/pce_adapter.py` | 1 | 2 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | PCEAdapterError, PCEAdapter |
| `harness/planner.py` | 1 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | PlanError, _priority(), plan() |
| `harness/platform_capabilities.py` | 1 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | _probe_filesystem(), _probe_socket(), _probe_subprocess(), _default_probes(), validate_worker_proof(), discover_capabilities(), route_execution(), dispatch_route() |
| `harness/plugins.py` | 1 | 2 | 4 | 6 | 0 | 0 | 0 | 0 | 0 | PluginError, PluginRegistry, _now(), _canonical(), validate_manifest(), capabilities() |
| `harness/policy.py` | 1 | 4 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | PolicyError, PolicyDenied, PolicyPathError, Policy |
| `harness/programme_completion.py` | 1 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | canonical_ids(), _mapped_valid(), _trusted_reviewers(), _revoked(), _revocation_key(), _independent_valid(), evaluate_programme_completion() |
| `harness/project_engine.py` | 1 | 2 | 6 | 10 | 0 | 0 | 0 | 0 | 0 | MockProvider, CompletionEngine, _sha256_bytes(), _sha256_file(), snapshot_digest(), run_tests_inprocess(), _approved_fixture_digest(), _rd() |
| `harness/projects.py` | 1 | 4 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | RegistryError, DuplicateProject, StaleStateError, ProjectRegistry, _now() |
| `harness/provider_gate.py` | 1 | 2 | 5 | 16 | 0 | 0 | 0 | 0 | 0 | ProviderGateError, ProviderGate, payload_digest(), _validate_request_options(), reservation_estimate(), _default_requests(), _history() |
| `harness/provider_policy_bridge.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | BridgeError, ProviderPolicyBridge |
| `harness/provider_stream.py` | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | ProviderStreamError, run_gated_stream() |
| `harness/providers.py` | 1 | 2 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | ProviderError, ProviderRegistry, is_zero_cost() |
| `harness/publication_integrity.py` | 1 | 0 | 17 | 0 | 0 | 0 | 0 | 0 | 0 | _root_real(), _contained_no_symlink(), verify_runtime_outside_source(), parse_manifest(), _read_manifest(), _check_required(), verify_local_manifest(), _git_dir(), parse_git_index(), _read_index(), _git_blob_sha(), verify_git_index(), _read_loose_object(), _resolve_commit(), _tree_lookup(), verify_git_commit(), verify_staged_and_committed() |
| `harness/publication_policy.py` | 1 | 2 | 5 | 2 | 0 | 0 | 0 | 0 | 0 | PublicationPolicyError, PublicationAuthority, policy_digest(), validate_publication(), _parse_ts(), _norm_time(), _canonical_digest() |
| `harness/queue.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | QueueError, DurableQueue |
| `harness/rea.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | _first_readme(), inspect(), to_markdown(), write_spec() |
| `harness/requirement_package_validator.py` | 1 | 0 | 33 | 0 | 0 | 0 | 0 | 0 | 0 | _root_real(), _resolve_safe(), _exists(), _size_ok(), _sha256(), _text(), _read_small_file(), _git_head(), _as_list(), _is_str_list(), _is_nonempty_str(), _ast_for(), _symbol_ok(), _test_ok(), _count_tests(), _normalize_criteria_row(), _normalize_criteria_registry(), _normalize_criteria_argument(), _load_authoritative_criteria(), _schema_payload() … |
| `harness/requirements_authority.py` | 1 | 2 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | AuthorityError, RequirementsAuthority |
| `harness/requirements_cli.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `harness/requirements_engine.py` | 1 | 2 | 3 | 34 | 0 | 0 | 0 | 0 | 0 | RequirementsEngineError, RequirementsEngine, _now(), _canon(), _digest() |
| `harness/requirements_runner.py` | 1 | 2 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | RunnerError, ProgrammeRunner |
| `harness/research.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _best_excerpt(), _slug(), run_research() |
| `harness/sandbox.py` | 1 | 2 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | SandboxError, ToolSandbox |
| `harness/schema.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | _yaml_ids(), validate_registries(), validate_json_object(), validate_repo(), validate_state(), main() |
| `harness/sdk.py` | 1 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | AetheriusSDK |
| `harness/search.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 1 | _default_opener(), brave_search(), robots_allowed() |
| `harness/skills.py` | 1 | 1 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | SkillError, _redact(), _excerpt(), _severity_order(), _empty_result(), scan_skill(), parse_frontmatter(), load_skill(), discover() |
| `harness/specification.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | parse_registry(), assess_completeness(), propose_elaboration() |
| `harness/standing_policy.py` | 1 | 2 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | PolicyError, StandingPolicy |
| `harness/storage.py` | 1 | 5 | 4 | 21 | 0 | 0 | 0 | 0 | 0 | StorageError, SchemaError, MigrationError, JsonExecutionStore, ExecutionCompatStore, sqlite_available(), _initial_doc(), _canonical(), _digest() |
| `harness/store.py` | 1 | 3 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | StoreError, StateLocked, JsonStore |
| `harness/streaming.py` | 1 | 2 | 2 | 3 | 0 | 0 | 0 | 0 | 0 | StreamError, BudgetedStream, parse_sse(), parse_jsonl() |
| `harness/tasks.py` | 1 | 5 | 3 | 29 | 0 | 0 | 0 | 0 | 0 | TaskError, EvidenceError, TransitionError, VerificationError, TaskBoard, _now(), sha256_file(), json_dump() |
| `harness/ternary.py` | 1 | 0 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | validate_digits(), int_to_balanced(), balanced_to_int(), _check_len(), canonical(), to_unbalanced(), int_to_unbalanced(), _int_to_unbalanced(), from_unbalanced(), add(), multiply(), add_unbalanced(), multiply_unbalanced(), negate() |
| `harness/test_evidence.py` | 1 | 2 | 6 | 14 | 0 | 0 | 0 | 0 | 0 | EvidenceValidationError, Collector, _git(), _sha256_file(), _flat(), collect(), validate(), main() |
| `harness/test_evidence_validate.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | _isb(), _isint(), check_v31(), validate_doc(), main() |
| `harness/tests` | 78 | 149 | 35 | 688 | 0 | 0 | 0 | 0 | 2 | TestRound11, Base, TestA1Verification, TestA2Approvals, TestA3Pagination, TestD1DNSFailClosed, TestRequirementsEngine, TestReadinessAndCheckpoint, TestOpenRouterTransport, TestProviderGateEstimateRegression, T, TestPrimitives, TestBackupRestore, TestRound15, _pub(), _sign(), Round21Base, TestConcurrencyAndRaces, TestAtomicLifecycle, TestMigrationAndFailClosed … |
| `harness/tool_boundary.py` | 1 | 9 | 14 | 52 | 0 | 0 | 0 | 0 | 0 | ToolBoundaryError, ToolRegistrationError, ToolProtocolError, ToolPolicyDenied, ToolIsolationError, ToolExecutionError, ToolRegistry, MCPSession, ToolBoundary, _now(), _canonical(), _sha256_bytes(), digest_obj(), _contains_secret(), redact_text(), sanitize_value(), _validate_schema_definition(), validate_value(), unsanitised_manifest_secret(), validate_tool_manifest() … |
| `harness/validation.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | _sha(), _tree(), validate_checkpoint() |
| `harness/vault.py` | 1 | 1 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | VaultError, _rotl(), _quarter(), chacha20_block(), chacha20_xor(), poly1305(), _pad16(), _aead_tag(), aead_encrypt(), aead_decrypt(), derive_key(), collect(), create_backup(), restore_backup(), verify_archive() |
| `harness/web.py` | 1 | 1 | 4 | 1 | 0 | 0 | 0 | 0 | 0 | SafeRedirect, strip_html(), host_blocked(), _open_with_checked_redirects(), fetch_text() |
| `harness/worker_adapters.py` | 1 | 4 | 7 | 19 | 0 | 0 | 0 | 0 | 0 | IsolatedWorkerAdapter, GitHubActionsAdapter, CrabboxAdapter, LocalContainerAdapter, _norm_digest(), _norm_git_blob(), proof_core_digest(), validate_isolation_proof(), _qualification_reasons(), adapter_capabilities(), adapter_for() |
| `harness/worker_isolation_probe.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 7 | _can_write(), check_filesystem(), check_cross_project(), check_credentials(), check_network(), check_resource_limits(), check_process_termination(), check_cleanup(), _arg(), build_proof(), main() |
| `harness/worker_qualification.py` | 1 | 8 | 8 | 35 | 0 | 0 | 0 | 0 | 0 | QualificationError, QualificationStateError, QualificationAuthorizationError, QualificationProofError, QualificationStore, QualificationController, QualificationContractError, GitHubActionsQualificationTransport, _now(), _canonical(), _digest(), _norm_digest(), validate_qualification_config(), prepare_push_qualification_request(), validate_publication_preflight(), validate_operational_dispatch() |
| `harness/workers.py` | 1 | 8 | 8 | 40 | 0 | 0 | 0 | 0 | 0 | WorkerError, WorkerDisabled, WorkerContractError, WorkerAuthorizationError, WorkerStateError, WorkerAccountingError, WorkerRegistry, AgentBridge, _now(), _canonical(), _digest(), build_job_spec(), spec_digest(), validate_job_spec(), dispatch_worker(), capabilities() |
| `harness/workflow.py` | 1 | 5 | 4 | 24 | 0 | 0 | 0 | 0 | 0 | WorkflowError, WorkflowStateError, WorkflowBlockedError, WorkflowStore, WorkflowEngine, _now(), _sync_workflow(), _run_locked(), run() |
| `harness/workspace.py` | 1 | 6 | 5 | 23 | 0 | 0 | 0 | 0 | 0 | WorkspaceError, WorkspaceDenied, IsolationUnavailable, Workspace, WorkspacePolicy, WorkspaceRegistry, is_protected(), ignore_protected(), _clean_rel(), capabilities(), require_isolated_worker() |
| `verification/migrations` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | sha1_blob(), safe_join(), load(), main() |
| `web/app.py` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | route(), make_handler() |

### Settings / configuration / schemas / policies (2)

`pyproject.toml`, `reports/remote-isolation-requalification-package.json`

### Plugins / extensions / adapters / connectors / skills / providers (62)

`AGENTS.md`, `assessments/pi-agent-round9.md`, `assessments/pi-agent-round9.json`, `assessments/pi-agent.md`, `assessments/pi-agent.json`, `agents/reviewer.md`, `agents/researcher.md`, `agents/engineer.md`, `agents/supervisor.md`, `agents/security.md`, `docs/PROVIDER_RUNTIME_DECISION.md`, `docs/GENERATIVE_AND_AGENTIC_MODES.md`, `docs/LIVE_PROVIDER_APPROVAL_OPENROUTER.md`, `docs/ROUND26_AGENT_BRIDGE_INTEGRATION_REPORT.md`, `extensions/aetherius_app.ts`, `extensions/harness_bridge.ts`, `extensions/repo_sync.ts`, `extensions/research_tool.ts`, `extensions/repo_batch.ts`, `extensions/mission.ts`, `extensions/subagents.ts`, `extensions/receipts.ts`, `harness/plugins.py`, `harness/agent_bridge.py`, `harness/skills.py`, `harness/agent_runtime.py`, `harness/worker_adapters.py`, `harness/pce_adapter.py`, `harness/provider_policy_bridge.py`, `harness/providers.py`, `harness/agent_bridge_integration.py`, `harness/provider_stream.py`, `harness/agent_bridge_tools.py`, `harness/provider_gate.py`, `harness/execution_adapters.py`, `harness/tests/test_skillscan_mcp.py`, `harness/tests/test_p1_modules.py`, `harness/tests/test_agent_bridge_integration.py`, `harness/tests/test_benchmark_plugins.py`, `harness/tests/test_skill_security_hardening.py`, `harness/tests/test_provider_stream.py`, `harness/tests/test_roadmap_modules.py`, `harness/tests/test_provider_accounting.py`, `harness/tests/test_provider_policy_bridge.py`, `harness/tests/test_p2_modules.py`, `verification/g19-logs/MANIFEST-modules-corrected.txt`, `verification/g19-logs/MANIFEST-modules.txt`, `verification/g19-logs/module-results-corrected.txt`, `verification/g19-logs/module-results.txt`, `verification/g19-logs/module-list.txt`, `verification/g19-logs/module-error-tracebacks.txt`, `verification/g19-logs/qualification-under-adapter-v3.txt`, `registry/PI_AGENT_BACKLOG.json`, `skills/aetherius-cloud-sync/SKILL.md`, `skills/genesis-model-build/SKILL.md`, `skills/pi-agent-engineering/SKILL.md`, `second-brain/notes/AETHERIUS-MOBILE-AGENT-FOUNDATION.md`, `second-brain/notes/research/opencode-go-endpoint-reference-for-pi-agent-gate-20261219.md`, `reports/live-provider-result-OPENCODE-GO-0002.json`, `reports/live-provider-result-OPENROUTER-0001.json`, `reports/live-provider-result-OPENCODE-GO-0001.json`, `reports/live-provider-approval-OPENROUTER.json`

### Workflows / deployment (4)

`.github/workflows/g19-qualification.yml`, `.github/workflows/isolated-worker.yml`, `.github/workflows/validate.yml`, `.github/workflows/isolated-worker-qualification.yml`

### Complete top-level folder inventory (15 roots)

`verification` (194), `harness` (169), `docs` (103), `reports` (30), `second-brain` (14), `registry` (13), `(root files)` (12), `extensions` (8), `assessments` (6), `agents` (5), `.github` (4), `research` (3), `skills` (3), `web` (3), `departments` (1)


## LedgerLands

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 2 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 1 | defineConfig |
| `apps/api` | 4 | 0 | 0 | 0 | 5 | 11 | 0 | 0 | 11 | resolveMatchBackend, PracticeLedger, LedgerEntry, buildApp, BuiltApp |
| `apps/web` | 4 | 0 | 0 | 0 | 20 | 0 | 3 | 0 | 0 | defineConfig, App, dailyShop, TOKENS, QUESTS, RARITY_COLORS, QuestDef, ShopListing, getBoard, createMatch, sendCommand, fetchReplay, fetchLeaderboard, listTournaments, tournamentAction, createTournament, registerTournament, reportTournamentResult, subscribe, WebTournament … |
| `packages/aetherius-sdk` | 1 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | AetheriusClient, AetheriusClientOptions |
| `packages/auth` | 4 | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 | NotConfiguredAdapter, MockFederatedAdapter, MockWalletAdapter, MockPasskeyAdapter, AuthError, DevAuthAdapter, AuthProvider, Role, AuthPrincipal, AuthAdapter, DevSession, safeEqual, AuthPolicyError, ProductionGuard, MfaService, AuthService, DEFAULT_AUTH_POLICY, MfaMethod, MfaEnrollment, AuthPolicy … |
| `packages/blockchain` | 1 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | flagsFromEnv, SimulatedWalletAdapter, SimulatedSettlementAdapter, FUN_TOKEN_REFERENCE, SUPPORTED_ASSETS, DEFAULT_FEATURE_FLAGS, ChainId, AssetConfig, WalletAdapter, SettlementAdapter, NftAdapter, RandomnessAdapter, SwapAdapter, FeatureFlags |
| `packages/game-ai` | 4 | 0 | 0 | 0 | 33 | 0 | 0 | 0 | 0 | maximumBid, decideBid, MIN_INCREMENT, BidDecision, weightsFor, groupTiles, groupOf, groupOwnership, valuePropertyFor, cashValueFor, valueTilesFor, evaluateTrade, preservesLiquidity, VALUATION_WEIGHTS, REFERENCE_DIFFICULTY, ValuationWeights, PropertyValuation, TradeEvaluation, chooseTradeProposal, evaluateIncomingTrade … |
| `packages/game-engine` | 13 | 0 | 0 | 0 | 65 | 0 | 1 | 0 | 1 | checkInvariants, economySummary, InvariantViolation, EconomySummary, FIXTURES, Fixture, FixtureDriver, FixturePlayer, RecordedStep, RecordedCommand, canonicalJson, sha256, canonicalState, stateHash, eventStream, eventsHash, oracleHash, cloneMatchState, cloneMatchStateDeep, MatchStateCloner … |
| `packages/ledger` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | LedgerError, DoubleEntryLedger, LedgerAccountCode, LedgerEntryType, LedgerPosting |
| `packages/marketplace` | 4 | 0 | 0 | 0 | 14 | 0 | 0 | 0 | 0 | OfferService, AuctionService, BundleService, OfferStatus, Offer, AuctionStatus, Auction, Bundle, MarketplaceError, MarketplaceService, MARKETPLACE_FEE_BPS, MarketplaceAssetKind, ListingStatus, MarketplaceListing |
| `packages/match-store` | 10 | 0 | 0 | 0 | 58 | 0 | 0 | 0 | 1 | createPGliteClient, PGliteStoreClient, MATCH_STORE_DDL, asPrismaStoreClient, ConcurrencyError, BackendError, PostgresBackend, SNAPSHOT_FORMAT_VERSION, DbMatchRow, DbCommandRow, DbSnapshotRow, DbCorrectionRow, PrismaStoreTx, PrismaStoreClient, isHeaderOnly, MemoryBackend, FileBackend, PersistedCommand, MatchSnapshot, MatchCorrection … |
| `packages/matchmaking` | 7 | 0 | 0 | 0 | 25 | 0 | 0 | 0 | 0 | SkillBandConfig, QueueEntryStatus, QueueRow, MatchmakingStore, MatchmakingError, MatchmakingService, SUPPORTED_QUEUES, DEFAULT_SKILL_BANDS, QueueName, QueueEntry, MatchFound, formTwoVTwoTeams, DurableMatchmakingService, DurableMatchmakingRunner, DEFAULT_DURABLE_CONFIG, GameMode, MatchmakingConfig, Assignment, MatchFactory, MemoryMatchmakingStore … |
| `packages/ranked` | 2 | 0 | 0 | 0 | 9 | 0 | 0 | 0 | 0 | tierFor, settleHeadToHead, blankRating, leaderboard, DEFAULT_RATING_CONFIG, RankTier, RatingConfig, PlayerRating, MatchOutcome |
| `packages/shared-types` | 1 | 0 | 0 | 0 | 29 | 0 | 0 | 0 | 0 | PlayerId, MatchId, TileId, BalanceKind, TileType, PropertyEconomics, BoardTile, PropertyState, PlayerState, MatchStatus, MatchMode, TeamId, TeamState, TeamRules, AuctionBid, AuctionState, TradeStatus, TradeOffer, TradeState, MatchState … |
| `packages/tournaments` | 2 | 0 | 0 | 0 | 22 | 0 | 0 | 0 | 0 | swissStandings, firstRoundPairs, pairRound, createSwiss, applySwissResult, buildRoundRobin, applyRoundRobinResult, roundRobinStandings, DEFAULT_SWISS, SwissResult, SwissConfig, SwissPlayer, SwissState, StandingRow, RoundRobinState, TournamentError, TournamentService, TournamentStatus, BracketFormat, BracketSide … |
| `scripts/bench-postgres.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |  |
| `scripts/lib` | 1 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | playMatch, summarise, teamDiagnostics, PLAYER_IDS, FFA_TEAMS, TEAM_2V2_TEAMS |
| `scripts/profile-clone.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/profile-engine.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |  |
| `scripts/simulate-teams.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/smoke.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/team-economy.mjs` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |  |
| `tests/e2e` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |

### Settings / configuration / schemas / policies (16)

`package.json`, `build.yaml`, `packages/ranked/package.json`, `packages/ledger/package.json`, `packages/aetherius-sdk/package.json`, `packages/shared-types/package.json`, `packages/auth/package.json`, `packages/marketplace/package.json`, `packages/game-engine/package.json`, `packages/matchmaking/package.json`, `packages/blockchain/package.json`, `packages/game-ai/package.json`, `packages/match-store/package.json`, `packages/tournaments/package.json`, `apps/web/package.json`, `apps/api/package.json`

### Plugins / extensions / adapters / connectors / skills / providers (4)

`AGENT.md`, `packages/auth/src/providers.ts`, `packages/marketplace/test/extensions.test.ts`, `packages/marketplace/src/extensions.ts`

### Workflows / deployment (4)

`docker-compose.yml`, `.github/workflows/ci.yml`, `apps/web/Dockerfile`, `apps/api/Dockerfile`

### Complete top-level folder inventory (9 roots)

`packages` (96), `docs` (38), `apps` (19), `(root files)` (14), `scripts` (12), `integrations` (2), `.github` (1), `prisma` (1), `tests` (1)


## football-card-game

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `(root)` | 8 | 0 | 0 | 0 | 7 | 0 | 12 | 0 | 0 | MatchmakingInterface, FootballChessGame, FootChess3D, AICoachingDashboard, StoreInterface, UltimateFootballCardGame, PlayerCardEditor |
| `other main files/footchess-3d-ui.tsx` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | FootChess3D |
| `private/devTools` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `server/config` | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |  |
| `server/models` | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |  |
| `src/Dashboards` | 4 | 0 | 0 | 0 | 4 | 0 | 8 | 0 | 0 | QuantumComputingDashboard, SecurityDashboard, InnovationRoadmapDashboard, MultiplayerSocialDashboard |
| `src/Market` | 1 | 0 | 0 | 0 | 1 | 0 | 2 | 0 | 0 | NFTCardMarketplace |
| `src/app-component.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | App |
| `src/assets` | 1 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 |  |
| `src/blockchain` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 |  |
| `src/components` | 43 | 0 | 0 | 0 | 47 | 0 | 56 | 0 | 0 | ThreeDGameInterface, FootballGameInterface, GameEconomyDashboard, ThreeDRenderer, GameEffect, EffectManager, EffectType, ClashTeamSetup, GameMechanicsSimulator, GameInfo, StadiumSpectators, CrowdSections, ChessFootballCardGame, FootballCardGameBoard, TeamSetup, FootballChess, ArchitectureVisualizationDashboard, GameBoard, FootballChessGame, Square … |
| `src/componets2` | 2 | 0 | 0 | 0 | 2 | 0 | 5 | 0 | 0 | ThreeDGameInterface, QuantumResearchExplorer |
| `src/constants` | 3 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | GAME_MODES, RENDERING_MODES, CARD_TYPES |
| `src/helpers` | 1 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | generatePossibleMoves, isInBounds, isInShootingRange |
| `src/hooks` | 2 | 0 | 0 | 0 | 2 | 0 | 4 | 0 | 0 | useQuantumResearch, useThreeDRenderer |
| `src/logic` | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 | 0 | GameEngine, Square, GameState, GameActionType, GameAction |
| `src/models` | 1 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | Card, Player, Team, Position, FoulType, InjuryType, PlayerStats, Formation |
| `src/state` | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | gameStateReducer |
| `src/technical` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `src/updated-app-clash.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | App |
| `src/updated-app.ts` | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | App |
| `src/utils` | 5 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | QUANTUM_RESEARCH_DOMAINS, simulateResearchProgress, validateMove, generateAICoachingRecommendations, simulateSkillProgression, getMovementPattern, getMovementDescription, isValidMove, getChessPieceType, updateGameState |

### Settings / configuration / schemas / policies (2)

`package.json`, `build.yaml`

### Plugins / extensions / adapters / connectors / skills / providers (3)

`src/components/SkillBreakdown.tsx`, `src/hooks/useQuantumResearch.ts`, `src/hooks/useThreeDRenderer.ts`

### Workflows / deployment (0)



### Complete top-level folder inventory (10 roots)

`src` (161), `(root files)` (31), `public` (13), `docs` (7), `private` (6), `server` (6), `docker` (2), `other main files` (2), `.devcontainer` (1), `.vscode` (1)


## Poietek

### Settings / configuration / schemas / policies (10)

`_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/public/poietek.webmanifest`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src-tauri/Cargo.toml`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/manifest.webmanifest`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/starter_apps__web__public__manifest.webmanifest`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v1_10__native__src-tauri__Cargo.toml`, `build.yaml`, `package.json`, `public/poietek.webmanifest`, `src-tauri/Cargo.toml`, `src/poietek/settings`

### Plugins / extensions / adapters / connectors / skills / providers (46)

`AGENTS.md`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Devin_Handoff_v3_1/Poietek_Devin_Handoff_v3_1/AGENTS.md`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/docs/178_MULTI_PROVIDER_CAPABILITY_ROUTER_CODE.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers/CapabilityRouter.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers/FirebaseRestProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers/LocalProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers/SupabaseRestProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/providers/types.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Implementation_Build_171_180_v3_1/Poietek_Implementation_Build_v3_1/repo-overlay/src/poietek/react/PoietekRuntimeProvider.tsx`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/06_AUDIO_MIDI_HARDWARE_PLUGIN_ARCHITECTURE.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/107_CONSOLE_PROFILE_ADAPTER_SDK.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/12_SECURITY_PRIVACY_EXTENSIONS_SDK_OPERATIONS.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/178_MULTI_PROVIDER_CAPABILITY_ROUTER_CODE.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/18_PLUGIN_HOST_SYNTHESIS_MODULATION_EFFECTS_MASTERING_ARCHITECTURE.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/42_STORAGE_PROVIDER_SDK_ROUTING_CONTRACT.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/44_EXTENSION_PLUGIN_MANIFEST_PERMISSION_MODEL.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/StorageProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/extension-manifest.schema.v1.json`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/storage-provider-manifest.schema.v1.json`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_1_docs__79_MANAGED_SERVICES_MONETIZATION_FREE_PROVIDER_ABSTRACTION.txt`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_1_packages__rights__src__SocietyConnector.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_2_packages__blockchain__src__BlockchainAnchorProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_4_packages__console__src__ConsoleAdapter.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_6_packages__content-intelligence__src__GenreTaxonomyProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_7_packages__chains__src__ChainEvidenceAdapter.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_packages__backend-contracts__src__BackendProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v2_packages__backend-contracts__src__LocalOnlyBackendProvider.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v3_1_repo-overlay__src__poietek__providers__CapabilityRouter.ts`, `_archive/legacy-sds-2026-08-22/zip-files/Poietek_Master_Development_Library_v3_1/Poietek_Master_Library_v3_1/v3_1_repo-overlay__src__poietek__react__PoietekRuntimeProvider.tsx`, `docs/volumes/12_PLUGIN_SDK_DEVELOPER_DOCUMENTATION.md`, `src/components/rack/ActionExtensionWorkshopDevice.tsx`, `src/components/rack/rackModuleCatalog.ts`, `src/poietek/ai/adapters.ts`, `src/poietek/creative-os/extension.ts`, `src/poietek/engines/extension.ts`, `src/poietek/hardware/extension.ts`, `src/poietek/platform/extension.ts`, `src/poietek/providers`, `src/poietek/providers/CapabilityRouter.ts`, `src/poietek/providers/FirebaseRestProvider.ts`, `src/poietek/providers/LocalProvider.ts`, `src/poietek/providers/SupabaseRestProvider.ts`, `src/poietek/providers/types.ts`, `src/poietek/react/PoietekRuntimeProvider.tsx`, `src/poietek/unified/extension.ts`

### Workflows / deployment (5)

`.github/workflows/ci.yml`, `.github/workflows/package-desktop.yml`, `.github/workflows/package-mobile.yml`, `.github/workflows/quality.yml`, `.github/workflows/release.yml`

### Complete top-level folder inventory (15 roots)

`_archive` (468), `src` (328), `docs` (74), `native-core` (57), `tests` (46), `(root files)` (34), `src-tauri` (29), `references` (14), `scripts` (14), `packages` (10), `bridges` (8), `platform` (8), `public` (8), `.github` (7), `deployment` (1)


## Universal-Bridge

### Settings / configuration / schemas / policies (2)

`.editorconfig`, `build.yaml`

### Plugins / extensions / adapters / connectors / skills / providers (16)

`.vscode/extensions.json`, `include/ubridge/bridge_modules.hpp`, `profiles/cubase.adapter.json`, `profiles/mpc-beats.adapter.json`, `profiles/reason.adapter.json`, `src/adapters`, `src/adapters/bridge_modules.cpp`, `src/plugins`, `src/plugins/vst3`, `src/plugins/vst3/README.md`, `src/plugins/vst3/bridge_controller.cpp`, `src/plugins/vst3/bridge_controller.hpp`, `src/plugins/vst3/bridge_ids.hpp`, `src/plugins/vst3/bridge_processor.cpp`, `src/plugins/vst3/bridge_processor.hpp`, `src/plugins/vst3/factory.cpp`

### Workflows / deployment (2)

`.github/workflows/ci.yml`, `.github/workflows/codeql.yml`

### Complete top-level folder inventory (17 roots)

`src` (34), `(root files)` (33), `docs` (31), `include` (19), `output` (19), `evidence` (18), `profiles` (8), `fixtures` (7), `licenses` (7), `research` (5), `.github` (4), `packaging` (3), `.vscode` (2), `tests` (2), `tools` (2), `examples` (1), `release` (1)


## hive-mind-rea-template

### Module/core groups (all folders with extracted symbols)

| Module group | Files | Classes | Functions | Methods | Exports | Routes | Hooks | Structs/Enums/Tables/Cmdlets/Traits | Env vars | Symbols |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `.opencode/plugins` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/audit-js-links.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |  |
| `scripts/audit-links.py` | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |  |
| `scripts/benchmark_targets.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | read(), classify(), main() |
| `scripts/bootstrap.py` | 1 | 0 | 19 | 0 | 0 | 0 | 0 | 0 | 7 | paint(), say(), head(), home(), config_root(), data_root(), opencode_config_path(), opencode_agents_dir(), hermes_home(), workspace_root(), find_bin(), merge_json(), write_text(), build_mcp_block(), write_opencode(), write_hermes(), scaffold_vault(), report_missing(), main() |
| `scripts/build_index.py` | 1 | 0 | 15 | 0 | 0 | 0 | 0 | 0 | 0 | rel_posix(), should_skip(), read_text(), find_headings(), first_title(), split_chunks(), hard_wrap(), flatten_facts(), load_stack_facts(), sha256_file(), parse_activity(), parse_inbox(), project_facts(), build(), main() |
| `scripts/build_requirement_audit.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | main() |
| `scripts/doctor.py` | 1 | 2 | 19 | 3 | 0 | 0 | 0 | 0 | 8 | Result, Report, paint(), run(), which(), port_open(), human(), total_ram_gb(), data_dir(), config_dir(), check_platform(), check_python(), check_resources(), check_core_binaries(), check_optional_binaries(), check_ollama(), check_ports(), check_mcp(), check_layout(), check_vault() … |
| `scripts/office.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | load(), as_table(), as_sections(), parse_markdown(), write_csv(), write_xlsx(), write_docx(), write_pptx(), main() |
| `scripts/query.py` | 1 | 0 | 11 | 0 | 0 | 0 | 0 | 0 | 0 | connect(), fts_query(), cmd_stats(), cmd_search(), cmd_docs(), cmd_doc(), cmd_facts(), cmd_runs(), cmd_assets(), cmd_sources(), main() |
| `scripts/rea_evidence.py` | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 1 | sha(), classify(), account(), main() |
| `scripts/rebrand_inventory.py` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | skipped(), walk(), main() |
| `scripts/research.py` | 1 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | fetch(), strip_tags(), search_marginalia(), search_hn(), search_wiki(), wiki_summary(), readable_text(), emit(), main() |
| `scripts/rollback_build.py` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | main() |
| `scripts/sync_second_brain.py` | 1 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | needs_copy(), sync_project_db(), sync_vault(), write_log(), main() |
| `scripts/track_status.py` | 1 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | connect(), load(), sync(), rows(), write_note(), main() |
| `scripts/visual_regression.py` | 1 | 1 | 3 | 1 | 0 | 0 | 0 | 0 | 1 | Quiet, similarity(), capture(), main() |
| `scripts/viz.py` | 1 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | load_rows(), series(), esc(), svg_bar(), svg_line(), svg_pie(), html_wrap(), mermaid_flowchart(), mermaid_mindmap(), main() |
| `tools/agent-preflight.ps1` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 3 | 2 | param(), foreach(), Add-Result, Get-Prop, Invoke-McpProbe |
| `tools/install_windows.ps1` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 1 | 0 | param(), foreach(), Check-Command |
| `tools/repair-windows-admin.ps1` | 1 | 0 | 2 | 0 | 0 | 0 | 0 | 9 | 1 | param(), foreach(), Write-Section, Write-Ok, Write-Info, Write-Warn, Write-Bad, Write-Step, Get-SafeCim, Get-SafeDrive, Get-CommitStatus |
| `tools/trim-services.ps1` | 1 | 0 | 3 | 0 | 0 | 0 | 0 | 5 | 1 | sandbox(), foreach(), elseif(), Write-Section, Write-Ok, Write-Info, Write-Warn, Get-CommitGB |
| `tools/wire-craft-anything.ps1` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 2 | all(), Say |

### Settings / configuration / schemas / policies (0)



### Plugins / extensions / adapters / connectors / skills / providers (51)

`AGENTS.md`, `tools/agent-preflight.ps1`, `obsidian-vault/Agent_Vocabulary_GrokBot.md`, `obsidian-vault/Agent_Vocabulary.md`, `.opencode/plugins/graphify.js`, `.opencode/skills/graphify/SKILL.md`, `.opencode/skills/graphify/.graphify_version`, `.opencode/skills/graphify/references/transcribe.md`, `.opencode/skills/graphify/references/github-and-merge.md`, `.opencode/skills/graphify/references/query.md`, `.opencode/skills/graphify/references/exports.md`, `.opencode/skills/graphify/references/extraction-spec.md`, `.opencode/skills/graphify/references/update.md`, `.opencode/skills/graphify/references/hooks.md`, `.opencode/skills/graphify/references/add-watch.md`, `docs/AGENT-ACTIONS.md`, `docs/SKILL-MARKET-ANALYSIS.md`, `docs/AGENT-PLATFORMS.md`, `hermes/profiles/nemotron-35-super-vl/skills/.curator_state`, `hermes/profiles/mimo-v26-flash/skills/.curator_state`, `hermes/profiles/glm-53-flash/skills/.curator_state`, `hermes/profiles/inkling-2-small/skills/.curator_state`, `hermes/profiles/longcat-2-5/skills/.curator_state`, `hermes/profiles/crouton-alpha/skills/.curator_state`, `hermes/profiles/beam/skills/.curator_state`, `hermes/profiles/iceman/skills/.curator_state`, `hermes/profiles/deepseek-v41-flash/skills/.curator_state`, `hermes/profiles/flint-40b/skills/.curator_state`, `hermes/profiles/nemotron-35-lightning/skills/.curator_state`, `opencode/agents/reviewer.md`, `opencode/agents/writer.md`, `opencode/agents/flint-40b.md`, `opencode/agents/designer.md`, `opencode/agents/longcat-2-5.md`, `opencode/agents/qa.md`, `opencode/agents/crouton-alpha.md`, `opencode/agents/iceman.md`, `opencode/agents/windows.md`, `opencode/agents/researcher.md`, `opencode/agents/deepseek-v41-flash.md`, `opencode/agents/glm-53-flash.md`, `opencode/agents/decider.md`, `opencode/agents/inkling-2-small.md`, `opencode/agents/finance.md`, `opencode/agents/mimo-v26-flash.md`, `opencode/agents/marketer.md`, `opencode/agents/nemotron-35-lightning.md`, `opencode/agents/coder.md`, `opencode/agents/hr.md`, `opencode/agents/nemotron-35-super-vl.md`, `opencode/agents/supervisor.md`

### Workflows / deployment (1)

`.github/workflows/build.yml`

### Complete top-level folder inventory (19 roots)

`hermes` (57), `docs` (44), `opencode` (22), `scripts` (17), `tests` (16), `graphify-out` (12), `obsidian-vault` (12), `.opencode` (11), `evidence` (11), `(root files)` (9), `samples` (8), `data` (5), `tools` (5), `grafana` (3), `platforms` (3), `.github` (1), `core` (1), `docker` (1), `mcp` (1)


## Product / application / catalogue feature groups

### Aetherius-OS

- `.github/`: 13 files; subdirs: workflows
- `.opencode/`: 11 files; subdirs: plugins, skills
- `apps/`: 1439 files; subdirs: Athena, Decentralized Messaging App, LedgerLands, accessibility, aetherius-access, aetherius-accessible, aetherius-accounts, aetherius-analytics, aetherius-api-lab, aetherius-app-suite, aetherius-archive, aetherius-athena-athletics, aetherius-athena-health, aetherius-backup, aetherius-bio-lab, aetherius-broadcast, aetherius-browser, aetherius-business, aetherius-calculator, aetherius-calendar, aetherius-camera, aetherius-campaigns, aetherius-canvas, aetherius-clipboard, aetherius-clock, aetherius-cloud, aetherius-commerce, aetherius-community, aetherius-companion, aetherius-compute, aetherius-compute-notebook, aetherius-contacts, aetherius-course-author, aetherius-crm, aetherius-crossplatform, aetherius-data-flows, aetherius-database, aetherius-design, aetherius-desktop, aetherius-devices, aetherius-diagnostics, aetherius-diskUtility, aetherius-documents, aetherius-drive, aetherius-earth-lab, aetherius-editor, aetherius-energy, aetherius-engine, aetherius-engineering, aetherius-engineering-studio
- `books/`: 798 files; subdirs: Architecture of Shadows Book
- `cloud/`: 2 files; subdirs: model-gateway
- `components/`: 202 files; subdirs: apps, business, elearning, health, iot, ops, quantum, services, settings, social, trading, utils
- `deploy/`: 6 files; subdirs: selfhost
- `docs/`: 550 files; subdirs: absorbed, adr, architecture, architecture-map, archive, audit, capabilities, evidence, project-fork-intake, reference, research, security
- `frontend/`: 4 files; subdirs: src
- `kernel/`: 23 files; subdirs: compute
- `lab/`: 1 files; subdirs: model-dev
- `legacy-imports/`: 6782 files; subdirs: Aetherial, Crossplatform---multiplatform, Niche_platform, QVA-merged, Quantum-OS, Veyra, VirtualAssistant, Web-platform-with-E-commerce-E-learning-social-media-job-hunting-post-articles-blockchain-ai, aetherial-platform, aetherion-engine, aetherium, self-building-ai
- `migrations/`: 465 files; subdirs: consolidated, consolidation-2026-12-25, history-backups, retirement
- `models/`: 1 files; subdirs: content-addressed
- `native/`: 68 files; subdirs: aether-boot, aether-boot-logic, kernel, scripts
- `notebooks/`: 3 files; subdirs: free-gpu
- `orchestration/`: 28 files; subdirs: app-automation, free-compute, hardware, hive, model-router, supervisor
- `packaging/`: 7 files; subdirs: mobile, vm
- `predecessors/`: 11 files; subdirs: aetherius-os-prototype, aetherius-os-worldclass-prototype, holonav-os
- `public/`: 6 files; subdirs: icons
- `registry/`: 10 files; subdirs: cloud
- `release/`: 10 files; subdirs: artifacts, evidence
- `research/`: 193 files; subdirs: build81, build83, build84, build85, build86, catalogue, chatgpt-genesis-project, codex-history, concepts, conversation-corpus, conversations, github-repos, lm-compression, owner-material, predecessor, projects, rea, recovered-inventory, text-document-inventory
- `src/`: 259 files; subdirs: ai, analysis, apps, context, eval, events, files, genesis, monitoring, network, placement, policy, programme, providers, realtime, relay, release, reputation, runners, scheduler, search, services, settings, state, steward, supply, toolchain, workers, workflows
- `src-tauri/`: 13 files; subdirs: capabilities, icons, src
- `tests/`: 68 files; subdirs: fixtures

### Aetherius_One

- `.github/`: 5 files; subdirs: workflows
- `audit/`: 7 files; subdirs: 2026-12-25, tools
- `docs/`: 114 files; subdirs: architecture, historical, qualification-history, reviews, scope
- `harness/`: 182 files; subdirs: integration_tests, tests
- `ide/`: 271 files; subdirs: .github, docs, references, workspace
- `migrations/`: 33 files; subdirs: consolidated, consolidation-2026-12-25
- `programme/`: 63 files; subdirs: control-state, knowledge, policies, reconciliation, recovered, registries, review-packages, tracking
- `research/`: 3 files; subdirs: genesis
- `second-brain/`: 14 files; subdirs: notes
- `skills/`: 3 files; subdirs: aetherius-cloud-sync, genesis-model-build, pi-agent-engineering

### Genesis

- `data/`: 3 files; subdirs: corpus, sft
- `docs/`: 65 files; subdirs: architecture, historical, scope
- `resources/`: 1 files; subdirs: datasets

### Agent-Bridge

- `.github/`: 1 files; subdirs: workflows
- `docs/`: 139 files; subdirs: adr, architecture, contracts, releases, requirements
- `examples/`: 4 files; subdirs: basic, integrations, local-model, tool-use
- `knowledge_fabric/`: 10 files; subdirs: evidence
- `migration/`: 29 files; subdirs: evidence, reports
- `models/`: 28 files; subdirs: providers
- `reports/`: 35 files; subdirs: v0.8
- `skills/`: 1 files; subdirs: aetherius-orchestrator
- `ui/`: 10 files; subdirs: assets, utils, vendor

### MAT

- `.github/`: 1 files; subdirs: workflows
- `archive/`: 50 files; subdirs: legacy-genesis, source-intake
- `assets/`: 5 files; subdirs: branding, diagrams, references, shared
- `book/`: 107 files; subdirs: archive, build, data, modules, reference-visuals, scenes, styles, vendor
- `data/`: 1467 files; subdirs: catalog, constants, indexes, intake, navigation, publication, quality, registries, research, schema, vocabularies
- `dist/`: 3 files; subdirs: studio
- `docs/`: 123 files; subdirs: 00-front-matter, 01-foundations, 02-data, 03-methodology, 04-visualization, 05-index, 06-governance, 07-migration, 08-back-matter, 09-production
- `output/`: 1 files; subdirs: pdf
- `records/`: 5229 files; subdirs: 0000-Origin-State, 0001-Hydrogen-H, 0002-Helium-He, 0003-Lithium-Li, 0004-Beryllium-Be, 0005-Boron-B, 0006-Carbon-C, 0007-Nitrogen-N, 0008-Oxygen-O, 0009-Fluorine-F, 0010-Neon-Ne, 0011-Sodium-Na, 0012-Magnesium-Mg, 0013-Aluminium-Al, 0014-Silicon-Si, 0015-Phosphorus-P, 0016-Sulfur-S, 0017-Chlorine-Cl, 0018-Argon-Ar, 0019-Potassium-K, 0020-Calcium-Ca, 0021-Scandium-Sc, 0022-Titanium-Ti, 0023-Vanadium-V, 0024-Chromium-Cr, 0025-Manganese-Mn, 0026-Iron-Fe, 0027-Cobalt-Co, 0028-Nickel-Ni, 0029-Copper-Cu, 0030-Zinc-Zn, 0031-Gallium-Ga, 0032-Germanium-Ge, 0033-Arsenic-As, 0034-Selenium-Se, 0035-Bromine-Br, 0036-Krypton-Kr, 0037-Rubidium-Rb, 0038-Strontium-Sr, 0039-Yttrium-Y, 0040-Zirconium-Zr, 0041-Niobium-Nb, 0042-Molybdenum-Mo, 0043-Technetium-Tc, 0044-Ruthenium-Ru, 0045-Rhodium-Rh, 0046-Palladium-Pd, 0047-Silver-Ag, 0048-Cadmium-Cd, 0049-Indium-In
- `scripts/`: 186 files; subdirs: __pycache__, archive, tests
- `studio/`: 51 files; subdirs: e2e, reader-e2e, src

