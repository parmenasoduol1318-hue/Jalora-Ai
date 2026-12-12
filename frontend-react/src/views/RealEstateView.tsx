import { useEffect, useRef, useState } from "react";
import { api, authenticatedFetch, mediaUrl } from "../lib/api";

type Props = {
  t: (key: string) => string;
  onToast: (message: string, error?: boolean) => void;
};

interface Listing {
  id: string;
  user_id?: string;
  organization_id?: string | null;
  assigned_agent_user_id?: string | null;
  title: string;
  description?: string;
  listing_type: "sale" | "rent" | "lease" | "short_stay" | "commercial_lease";
  property_type: "residential" | "commercial" | "industrial" | "agricultural" | "land" | "hospitality" | "mixed_use" | "development" | "other";
  status: "draft" | "pending_review" | "approved" | "active" | "paused" | "sold" | "rented" | "expired" | "rejected" | "archived";
  country: string;
  currency: string;
  city: string;
  locality: string;
  address?: string;
  price: number | null;
  bedrooms: number | null;
  bathrooms: number | null;
  area_sqm: number | null;
  land_area_sqm?: number | null;
  toilets?: number | null;
  living_rooms?: number | null;
  floors?: number | null;
  plot_dimensions?: string;
  parking_spaces?: number | null;
  year_built?: number | null;
  construction_status?: string;
  furnishing_status?: string;
  property_condition?: string;
  accessibility?: string;
  building_materials?: string;
  deposit_amount?: number | null;
  service_charge?: number | null;
  other_charges?: number | null;
  payment_frequency?: string;
  lease_duration?: string;
  negotiable?: boolean;
  availability_date?: string | null;
  amenities: string[];
  media_urls?: string[];
  source_url?: string;
  external_transaction_url?: string;
  jalora_transaction_authorized?: boolean;
  transaction_route?: "jalora" | "external" | "unavailable";
  verification_status: string;
  updated_at?: string | null;
  verification_checks?: VerificationCheck[];
  verification_disclaimer?: string;
}

interface PublicPropertySearchResult {
  title: string;
  url: string;
  domain: string;
  description: string;
}

interface VerificationCheck {
  verification_type: string;
  status: string;
  reviewed_at: string | null;
}

interface PropertyVerification {
  id: string;
  listing_id: string;
  submitted_by_user_id: string;
  verification_type: string;
  status: "PENDING" | "IN_REVIEW" | "VERIFIED" | "REJECTED" | "EXPIRED" | "NEEDS_MORE_INFORMATION";
  evidence_description: string;
  evidence_document_ids?: string[];
  decision_note: string;
  reviewed_at: string | null;
}

type VerificationReviewStatus = "IN_REVIEW" | "VERIFIED" | "REJECTED" | "NEEDS_MORE_INFORMATION" | "EXPIRED";

interface VerificationDocument {
  id: string;
  filename: string;
  mime_type: string;
  status: string;
}

interface SavedSearch {
  id: string;
  name: string;
  filters: Record<string, unknown>;
  enabled: boolean;
}

interface Lead {
  id: string;
  listing_id: string | null;
  name: string;
  email: string;
  phone: string;
  stage: string;
  notes: string;
  source?: string;
  assigned_agent_user_id?: string | null;
  follow_up_at?: string | null;
  lost_reason?: string;
}

const LEAD_STAGES = [
  "new",
  "contacted",
  "qualified",
  "viewing",
  "offer",
  "won",
  "lost",
] as const;

interface LeadActivity {
  id: string;
  activity_type: "note" | "call" | "email" | "meeting" | "task" | "status_change";
  content: string;
  actor_user_id: string;
  created_at: string | null;
}

interface Viewing {
  id: string;
  listing_id: string;
  lead_id: string | null;
  requested_by_user_id?: string | null;
  scheduled_at: string | null;
  status: string;
  notes: string;
}

interface Offer {
  id: string;
  listing_id: string;
  lead_id: string | null;
  buyer_name: string;
  amount: number;
  currency: string;
  status: string;
  terms: string;
}

interface Deal {
  id: string;
  listing_id: string;
  offer_id: string | null;
  status: string;
  stage_notes: string;
  participant_role?: "seller" | "buyer";
  listing_title?: string;
}

interface DealDocument {
  id: string;
  deal_id: string;
  title: string;
  content: string;
  status: string;
  review_note: string;
  executed_copy_document_id: string | null;
}

interface FinancialSummaryRow {
  currency: string;
  recorded_rent_income: string;
  recorded_expenses: string;
  net_recorded_cash_flow: string;
}

interface OfferHistoryEvent {
  id: string;
  from_status: string | null;
  to_status: string;
  amount: number | null;
  terms: string;
  note: string;
  created_at: string | null;
}
interface Lease {
  id: string;
  property_id: string;
  lead_id?: string | null;
  tenant_name: string;
  tenant_email: string;
  tenant_phone: string;
  status: string;
  start_date: string;
  end_date: string;
  rent_amount: number;
  currency: string;
  rent_due_day: number;
  tenant_account_linked?: boolean;
}

interface TenantPortalSchedule {
  id: string;
  period_start: string;
  period_end: string;
  due_date: string;
  amount_due: number;
  amount_paid: number;
  balance: number;
  currency: string;
  status: string;
}

interface TenantPortalLease {
  id: string;
  property: { id: string; title: string; city: string; media_urls: string[] };
  status: string;
  start_date: string;
  end_date: string;
  rent_amount: number;
  currency: string;
  rent_due_day: number;
  deposit_amount: number;
  schedules: TenantPortalSchedule[];
}

interface TenantInvitation {
  token: string;
  expires_at: string;
  delivery: "manual";
}

interface LeaseRenewal extends Lease {
  days_remaining: number;
  urgency: "critical" | "soon" | "planned";
  renewal_required: boolean;
}

interface LeaseRenewalOffer {
  id: string;
  lease_id: string;
  property_id: string;
  tenant_name: string;
  status: "sent" | "accepted" | "rejected";
  terms: {
    end_date?: string;
    rent_amount?: number;
    currency?: string;
    rent_due_day?: number;
  };
  response_note: string;
  offered_at: string | null;
  responded_at: string | null;
}

interface RentSchedule {
  id: string;
  lease_id: string;
  period_start: string;
  period_end: string;
  due_date: string;
  amount_due: number;
  amount_paid: number;
  currency: string;
  status: string;
  paid_at: string | null;
  reference: string;
  notes: string;
}

interface PropertyTenant {
  id: string;
  property_id: string | null;
  lease_id: string | null;
  name: string;
  email: string;
  phone: string;
  status: string;
  notes: string;
}
interface MaintenanceRequest {
  id: string;
  property_id: string;
  lease_id: string | null;
  submitted_by_user_id: string;
  title: string;
  description: string;
  category: string;
  urgency: string;
  status: string;
  cost: number | null;
  completion_note: string;
  attachment_document_ids: string[];
  attachments: Array<{ id: string; filename: string; mime_type: string }>;
}

interface PropertyDocument {
  id: string;
  listing_id: string | null;
  owner_user_id: string;
  document_id: string;
  filename: string;
  category: string;
  status: string;
  expires_at: string | null;
  notes: string;
}

interface PropertyConversation {
  id: string;
  listing_id: string | null;
  lead_id: string | null;
  owner_user_id: string;
  participant_user_id: string;
  subject: string;
  updated_at: string | null;
}

interface PropertyMessage {
  id: string;
  sender_user_id: string;
  content: string;
  attachment_document_ids: string[];
  read_at: string | null;
  created_at: string | null;
}
interface AgentProfile {
  id: string;
  user_id: string;
  organization_id: string | null;
  license_number: string;
  bio: string;
  specializations: string[];
  verification_status: string;
  verified_at: string | null;
}
interface RealEstateWorkspaces {
  roles: string[];
  preferred_role: string;
  active_role: string;
  onboarding_complete: boolean;
  organization_id: string | null;
}

interface RealEstateCapabilities {
  role: string;
  organization_id: string | null;
  user_id: string;
  sections: string[];
  capabilities: {
    can_manage_listings: boolean;
    can_view_crm: boolean;
    can_manage_crm: boolean;
    can_manage_viewings: boolean;
    can_manage_transactions: boolean;
    can_manage_agency: boolean;
    can_moderate_listings: boolean;
    can_submit_verification: boolean;
    can_review_verifications: boolean;
  };
}

interface OrganizationMember {
  id: string;
  user_id: string;
  role: string;
  created_at: string | null;
}

interface SavedProperty {
  id: string;
  listing_id: string;
  collection: string;
  note: string;
  listing: Listing;
}

const SECTION_LABELS: Record<string, string> = {
  overview: "Overview",
  discover: "Discover Properties",
  "my-listings": "My Listings",
  "saved-properties": "Saved Properties",
  "saved-searches": "Saved Searches",
  leads: "Leads & CRM",
  viewings: "Viewings & Appointments",
  transactions: "Transactions",
  agencies: "Agencies & Teams",
  "review-queue": "Listing Review",
  "verification-center": "Verification Centre",
  "property-management": "Property Management",
  "tenant-portal": "Tenant Portal",
  "ai-assistant": "AI Real Estate Assistant",
  "market-intelligence": "Market Intelligence",
  "messages": "Messages",
  "documents": "Documents",
  "agents": "Agents",
  "developments": "Developments",
};

const WORKSPACE_LABELS: Record<string, string> = {
  consumer: "Consumer / property seeker",
  tenant: "Tenant / renter",
  owner: "Property owner",
  landlord: "Landlord",
  property_manager: "Property manager",
  agent: "Real estate agent",
  agency: "Agency",
  developer: "Developer",
  investor: "Property investor",
};

const REAL_ESTATE_WORKSPACE_CARDS = [
  {
    role: "consumer",
    title: "Consumers & property seekers",
    description: "Search homes and land for sale or rent, save options, compare listings, and request viewings.",
    section: "discover",
    action: "Explore properties",
  },
  {
    role: "tenant",
    title: "Tenants & renters",
    description: "Open a lease shared by your landlord, review rent records, and send maintenance requests.",
    section: "tenant-portal",
    action: "Open tenant portal",
  },
  {
    role: "owner",
    title: "Property owners & landlords",
    description: "Publish your own listing and manage leases, rent records, maintenance, and property reports.",
    section: "overview",
    action: "Manage my properties",
  },
  {
    role: "property_manager",
    title: "Property managers",
    description: "Manage properties and rental operations within your authorized workspace.",
    section: "overview",
    action: "Open management",
  },
  {
    role: "agent",
    title: "Agents & agencies",
    description: "Work with listings, enquiries, viewings, and offers. Shared agency inventory requires organization membership.",
    section: "overview",
    action: "Open agent workspace",
  },
  {
    role: "developer",
    title: "Property developers",
    description: "Publish developments and manage buildings, phases, individual units, pricing, availability and sales enquiries.",
    section: "developments",
    action: "Open developer workspace",
  },
  {
    role: "investor",
    title: "Property investors",
    description: "Track saved opportunities, market signals, and your active property transactions.",
    section: "market-intelligence",
    action: "Open investor workspace",
  },
  {
    role: "agency",
    title: "Real estate agencies",
    description: "Coordinate agency inventory, team access, leads, appointments, and transactions.",
    section: "agencies",
    action: "Open agency workspace",
  },
] as const;

const readStoredSection = () => {
  const section = localStorage.getItem("jalora_real_estate_section");
  return section && Object.prototype.hasOwnProperty.call(SECTION_LABELS, section)
    ? section
    : "overview";
};

const isVideoMedia = (url: string) => /\.(?:mp4|webm)(?:[?#].*)?$/i.test(url);

export function RealEstateView({ t, onToast }: Props) {
  const loadVersion = useRef(0);
  const [listings, setListings] = useState<Listing[]>([]);
  const [searches, setSearches] = useState<SavedSearch[]>([]);
  const [savedProperties, setSavedProperties] = useState<SavedProperty[]>([]);
  const [recentlyViewed, setRecentlyViewed] = useState<Array<{ listing: Listing; viewed_at: string | null }>>([]);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<Listing[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [leadActivities, setLeadActivities] = useState<Record<string, LeadActivity[]>>({});
  const [expandedLeadActivities, setExpandedLeadActivities] = useState<Record<string, boolean>>({});
  const [leadStageDrafts, setLeadStageDrafts] = useState<Record<string, string>>({});
  const [leadLostReasonDrafts, setLeadLostReasonDrafts] = useState<Record<string, string>>({});
  const [savingLeadStageId, setSavingLeadStageId] = useState<string | null>(null);
  const [activityDrafts, setActivityDrafts] = useState<Record<string, string>>({});
  const [activityTypes, setActivityTypes] = useState<Record<string, LeadActivity["activity_type"]>>({});
  const [followUpDrafts, setFollowUpDrafts] = useState<Record<string, string>>({});
  const [viewings, setViewings] = useState<Viewing[]>([]);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [offerHistory, setOfferHistory] = useState<Record<string, OfferHistoryEvent[]>>({});
  const [deals, setDeals] = useState<Deal[]>([]);
  const [dealDocuments, setDealDocuments] = useState<Record<string, DealDocument[]>>({});
  const [dealDocumentTitle, setDealDocumentTitle] = useState("");
  const [dealDocumentTerms, setDealDocumentTerms] = useState("");
  const [dealDocumentReviewNotes, setDealDocumentReviewNotes] = useState<Record<string, string>>({});
  const [dealExecutedFiles, setDealExecutedFiles] = useState<Record<string, File | null>>({});
  const [crmSummary, setCrmSummary] = useState<Record<string, unknown> | null>(null);
  const [leases, setLeases] = useState<Lease[]>([]);
  const [tenantPortalLeases, setTenantPortalLeases] = useState<TenantPortalLease[]>([]);
  const [tenantPortalLoading, setTenantPortalLoading] = useState(false);
  const [tenantPortalError, setTenantPortalError] = useState("");
  const [tenantPortalHistoryTruncated, setTenantPortalHistoryTruncated] = useState(false);
  const [tenantPortalRefresh, setTenantPortalRefresh] = useState(0);
  const [tenantClaimToken, setTenantClaimToken] = useState("");
  const [tenantClaiming, setTenantClaiming] = useState(false);
  const [tenantInvitations, setTenantInvitations] = useState<Record<string, TenantInvitation>>({});
  const [tenantInvitationLoadingId, setTenantInvitationLoadingId] = useState<string | null>(null);
  const [leaseRenewals, setLeaseRenewals] = useState<LeaseRenewal[]>([]);
  const [leaseRenewalOffers, setLeaseRenewalOffers] = useState<LeaseRenewalOffer[]>([]);
  const [rentSchedules, setRentSchedules] = useState<RentSchedule[]>([]);
  const [tenants, setTenants] = useState<PropertyTenant[]>([]);
  const [maintenanceRequests, setMaintenanceRequests] = useState<MaintenanceRequest[]>([]);
  const [financialSummary, setFinancialSummary] = useState<FinancialSummaryRow[]>([]);
  const [propertyDocuments, setPropertyDocuments] = useState<PropertyDocument[]>([]);
  const [propertyDocumentFile, setPropertyDocumentFile] = useState<File | null>(null);
  const [propertyDocumentCategory, setPropertyDocumentCategory] = useState("other");
  const [propertyDocumentListingId, setPropertyDocumentListingId] = useState("");
  const [propertyConversations, setPropertyConversations] = useState<PropertyConversation[]>([]);
  const [selectedConversationId, setSelectedConversationId] = useState("");
  const [propertyMessages, setPropertyMessages] = useState<PropertyMessage[]>([]);
  const [conversationParticipantId, setConversationParticipantId] = useState("");
  const [conversationSubject, setConversationSubject] = useState("");
  const [messageText, setMessageText] = useState("");
  const [managementSummary, setManagementSummary] = useState<Record<string, number> | null>(null);
  const [capabilities, setCapabilities] = useState<RealEstateCapabilities | null>(null);
  const [organizationMembers, setOrganizationMembers] = useState<OrganizationMember[]>([]);
  const [reviewQueue, setReviewQueue] = useState<Listing[]>([]);
  const [verificationQueue, setVerificationQueue] = useState<PropertyVerification[]>([]);
  const [listingVerifications, setListingVerifications] = useState<PropertyVerification[]>([]);
  const [verificationDocuments, setVerificationDocuments] = useState<VerificationDocument[]>([]);
  const [verificationListingId, setVerificationListingId] = useState("");
  const [verificationType, setVerificationType] = useState<VerificationCheck["verification_type"]>("listing_authority");
  const [verificationDescription, setVerificationDescription] = useState("");
  const [selectedVerificationDocumentIds, setSelectedVerificationDocumentIds] = useState<string[]>([]);
  const [verificationStatuses, setVerificationStatuses] = useState<Record<string, VerificationReviewStatus>>({});
  const [verificationNotes, setVerificationNotes] = useState<Record<string, string>>({});
  const [verificationLoading, setVerificationLoading] = useState(false);
  const [selectedProperty, setSelectedProperty] = useState<Listing | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailName, setDetailName] = useState("");
  const [detailEmail, setDetailEmail] = useState("");
  const [detailPhone, setDetailPhone] = useState("");
  const [detailViewingAt, setDetailViewingAt] = useState("");
  const [detailLeadId, setDetailLeadId] = useState<string | null>(null);
  const [similarProperties, setSimilarProperties] = useState<Listing[]>([]);
  const [galleryFullscreen, setGalleryFullscreen] = useState(false);
  const [section, setSection] = useState(readStoredSection);
  const [city, setCity] = useState("");
  const [listingType, setListingType] = useState<"" | "sale" | "rent" | "lease" | "short_stay" | "commercial_lease">("");
  const [propertyType, setPropertyType] = useState<"" | "residential" | "commercial" | "industrial" | "agricultural" | "land" | "hospitality" | "mixed_use" | "development" | "other">("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [bedrooms, setBedrooms] = useState("");
  const [sortOrder, setSortOrder] = useState<"recent" | "price_asc" | "price_desc">("recent");
  const [listingOffset, setListingOffset] = useState(0);
  const [listingTotal, setListingTotal] = useState(0);
  const [naturalLanguageSearch, setNaturalLanguageSearch] = useState("");
  const [searchText, setSearchText] = useState("");
  const [bathrooms, setBathrooms] = useState("");
  const [minLandArea, setMinLandArea] = useState("");
  const [amenities, setAmenities] = useState("");
  const [currencyFilter, setCurrencyFilter] = useState("");
  const [agentFilter, setAgentFilter] = useState("");
  const [agencyFilter, setAgencyFilter] = useState("");
  const [listedAfter, setListedAfter] = useState("");
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [title, setTitle] = useState("");
  const [price, setPrice] = useState("");
  const [areaSqm, setAreaSqm] = useState("");
  const [landAreaSqm, setLandAreaSqm] = useState("");
  const [furnishingStatus, setFurnishingStatus] = useState("");
  const [jaloraTransactionAuthorized, setJaloraTransactionAuthorized] = useState(false);
  const [ownerApprovedSourceUrl, setOwnerApprovedSourceUrl] = useState("");
  const [creating, setCreating] = useState(false);
  const [transitioningId, setTransitioningId] = useState<string | null>(null);
  const [savingPropertyId, setSavingPropertyId] = useState<string | null>(null);
  const [mediaUploadId, setMediaUploadId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [leadName, setLeadName] = useState("");
  const [leadEmail, setLeadEmail] = useState("");
  const [leadListingId, setLeadListingId] = useState("");
  const [viewingListingId, setViewingListingId] = useState("");
  const [viewingLeadId, setViewingLeadId] = useState("");
  const [viewingAt, setViewingAt] = useState("");
  const [offerListingId, setOfferListingId] = useState("");
  const [offerLeadId, setOfferLeadId] = useState("");
  const [offerBuyer, setOfferBuyer] = useState("");
  const [offerAmount, setOfferAmount] = useState("");
  const [dealListingId, setDealListingId] = useState("");
  const [dealOfferId, setDealOfferId] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [leasePropertyId, setLeasePropertyId] = useState("");
  const [leaseLeadId, setLeaseLeadId] = useState("");
  const [leaseTenantName, setLeaseTenantName] = useState("");
  const [leaseTenantEmail, setLeaseTenantEmail] = useState("");
  const [leaseTenantPhone, setLeaseTenantPhone] = useState("");
  const [leaseStart, setLeaseStart] = useState("");
  const [leaseEnd, setLeaseEnd] = useState("");
  const [leaseRent, setLeaseRent] = useState("");
  const [renewalLeaseId, setRenewalLeaseId] = useState("");
  const [renewalEnd, setRenewalEnd] = useState("");
  const [renewalRent, setRenewalRent] = useState("");
  const [renewalNote, setRenewalNote] = useState("");
  const [rentScheduleLeaseId, setRentScheduleLeaseId] = useState("");
  const [rentScheduleStart, setRentScheduleStart] = useState("");
  const [rentScheduleEnd, setRentScheduleEnd] = useState("");
  const [rentScheduleDue, setRentScheduleDue] = useState("");
  const [rentPaymentScheduleId, setRentPaymentScheduleId] = useState("");
  const [rentPaymentAmount, setRentPaymentAmount] = useState("");
  const [rentReportStartDate, setRentReportStartDate] = useState("");
  const [rentReportEndDate, setRentReportEndDate] = useState("");
  const [rentReportCurrency, setRentReportCurrency] = useState("");
  const [rentReportDownloading, setRentReportDownloading] = useState(false);
  const [arrearsReportAsOfDate, setArrearsReportAsOfDate] = useState("");
  const [arrearsReportCurrency, setArrearsReportCurrency] = useState("");
  const [arrearsReportDownloading, setArrearsReportDownloading] = useState(false);
  const [expensePropertyId, setExpensePropertyId] = useState("");
  const [expenseCategory, setExpenseCategory] = useState("other");
  const [expenseAmount, setExpenseAmount] = useState("");
  const [expenseCurrency, setExpenseCurrency] = useState("KES");
  const [expenseDate, setExpenseDate] = useState(new Date().toISOString().slice(0, 10));
  const [expenseReference, setExpenseReference] = useState("");
  const [expenseNotes, setExpenseNotes] = useState("");
  const [expenseSaving, setExpenseSaving] = useState(false);
  const [landlordReportDownloading, setLandlordReportDownloading] = useState<string | null>(null);
  const [tenantName, setTenantName] = useState("");
  const [tenantEmail, setTenantEmail] = useState("");
  const [tenantPhone, setTenantPhone] = useState("");
  const [tenantPropertyId, setTenantPropertyId] = useState("");
  const [tenantLeaseId, setTenantLeaseId] = useState("");
  const [maintenancePropertyId, setMaintenancePropertyId] = useState("");
  const [maintenanceLeaseId, setMaintenanceLeaseId] = useState("");
  const [maintenanceTitle, setMaintenanceTitle] = useState("");
  const [maintenanceDescription, setMaintenanceDescription] = useState("");
  const [maintenanceCategory, setMaintenanceCategory] = useState("general");
  const [maintenanceUrgency, setMaintenanceUrgency] = useState<"low" | "normal" | "high" | "critical">("normal");
  const [maintenanceAttachmentDocumentIds, setMaintenanceAttachmentDocumentIds] = useState<string[]>([]);
  const [tenantMaintenanceLeaseId, setTenantMaintenanceLeaseId] = useState("");
  const [tenantMaintenanceTitle, setTenantMaintenanceTitle] = useState("");
  const [tenantMaintenanceDescription, setTenantMaintenanceDescription] = useState("");
  const [tenantMaintenanceCategory, setTenantMaintenanceCategory] = useState("general");
  const [tenantMaintenanceUrgency, setTenantMaintenanceUrgency] = useState<"low" | "normal" | "high" | "critical">("normal");
  const [tenantMaintenanceFiles, setTenantMaintenanceFiles] = useState<File[]>([]);
  const [tenantMaintenanceSubmitting, setTenantMaintenanceSubmitting] = useState(false);
  const [listingReportCategory, setListingReportCategory] = useState("inaccurate_location");
  const [listingReportDescription, setListingReportDescription] = useState("");
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiAnswer, setAiAnswer] = useState("");
  const [aiSources, setAiSources] = useState<string[]>([]);
  const [marketData, setMarketData] = useState<Record<string, unknown> | null>(null);
  const [agentProfile, setAgentProfile] = useState<AgentProfile | null>(null);
  const [agencyInventory, setAgencyInventory] = useState<Record<string, unknown> | null>(null);
  const [agentLicense, setAgentLicense] = useState("");
  const [agentBio, setAgentBio] = useState("");
  const [agentSpecializations, setAgentSpecializations] = useState("");
  const [workspaces, setWorkspaces] = useState<RealEstateWorkspaces | null>(null);
  const [onboardingRoles, setOnboardingRoles] = useState<string[]>(["consumer"]);
  const [onboardingPreferredRole, setOnboardingPreferredRole] = useState("consumer");
  const [discoverSources, setDiscoverSources] = useState<Array<Record<string, unknown>>>([]);
  const [discoverCountries, setDiscoverCountries] = useState<Array<Record<string, unknown>>>([]);
  const [developments, setDevelopments] = useState<Array<Record<string, unknown>>>([]);
  const [externalResults, setExternalResults] = useState<Array<Record<string, unknown>>>([]);
  const [propertySearchSource, setPropertySearchSource] = useState<"jalora" | "online">("jalora");
  const [onlinePropertyResults, setOnlinePropertyResults] = useState<PublicPropertySearchResult[]>([]);
  const [onlinePropertyQuery, setOnlinePropertyQuery] = useState("");
  const [onlinePropertyDisclaimer, setOnlinePropertyDisclaimer] = useState("");
  const [onlinePropertyError, setOnlinePropertyError] = useState("");
  const [onlinePropertyLoading, setOnlinePropertyLoading] = useState(false);
  const [developmentName, setDevelopmentName] = useState("");
  const [developmentCity, setDevelopmentCity] = useState("");
  const [developmentCountry, setDevelopmentCountry] = useState("KE");
  const [developmentCurrency, setDevelopmentCurrency] = useState("KES");
  const [developmentDescription, setDevelopmentDescription] = useState("");
  const [selectedDevelopmentId, setSelectedDevelopmentId] = useState("");
  const [unitReference, setUnitReference] = useState("");
  const [unitType, setUnitType] = useState("apartment");
  const [unitPrice, setUnitPrice] = useState("");
  const [unitBedrooms, setUnitBedrooms] = useState("");
  const [developmentUnits, setDevelopmentUnits] = useState<Array<Record<string, unknown>>>([]);
  const [mortgagePrincipal, setMortgagePrincipal] = useState("");
  const [mortgageRate, setMortgageRate] = useState("");
  const [mortgageYears, setMortgageYears] = useState("");
  const [mortgageResult, setMortgageResult] = useState<Record<string, unknown> | null>(null);
  const [mapMarkers, setMapMarkers] = useState<Array<Record<string, unknown>>>([]);
  const [mapCenter, setMapCenter] = useState<{ lat: number; lon: number } | null>(null);
  const [geocodeLocation, setGeocodeLocation] = useState("");
  const [nearbyQuery, setNearbyQuery] = useState("");
  const [yieldPrice, setYieldPrice] = useState("");
  const [yieldRent, setYieldRent] = useState("");
  const [yieldExpenses, setYieldExpenses] = useState("");
  const [yieldResult, setYieldResult] = useState<Record<string, unknown> | null>(null);

  const propertyLabel = (propertyId: string | null | undefined) => {
    if (!propertyId) return "Not linked";
    return listings.find((listing) => listing.id === propertyId)?.title || `Property ${propertyId.slice(0, 8)}`;
  };

  const tenantLeaseLabel = (tenant: PropertyTenant) => {
    if (!tenant.lease_id) return "Not linked";
    const lease = leases.find((item) => item.id === tenant.lease_id);
    if (!lease) return `Record ${tenant.lease_id.slice(0, 8)}`;
    return `${lease.status} · ${lease.currency} ${lease.rent_amount.toLocaleString()} · ends ${new Date(lease.end_date).toLocaleDateString()}`;
  };

  const load = async (requestedOffset = listingOffset, requestedSection = section) => {
    const version = ++loadVersion.current;
    setLoading(true);
    const optionalLoadErrors: string[] = [];
    const loadOptional = <T,>(path: string, fallback: T): Promise<T> =>
      api<T>(path).catch((error: unknown) => {
        optionalLoadErrors.push(
          `${path}: ${error instanceof Error ? error.message : String(error)}`,
        );
        return fallback;
      });
    setFinancialSummary([]);
    void api<{ totals: FinancialSummaryRow[] }>("/api/real-estate/reports/financial-summary")
      .then((result) => {
        if (version === loadVersion.current) {
          setFinancialSummary(result.totals || []);
        }
      })
      .catch((error) => {
        if (version === loadVersion.current) {
          onToast(error instanceof Error ? error.message : String(error), true);
        }
      });
    try {
      const params = new URLSearchParams();
      if (searchText.trim()) params.set("q", searchText.trim());
      if (city.trim()) params.set("city", city.trim());
      if (listingType) params.set("listing_type", listingType);
      if (requestedSection === "discover") {
        if (propertyType) params.set("property_type", propertyType);
        if (minPrice) params.set("min_price", minPrice);
        if (maxPrice) params.set("max_price", maxPrice);
        if (bedrooms) params.set("bedrooms", bedrooms);
        if (bathrooms) params.set("bathrooms", bathrooms);
        if (minLandArea) params.set("min_land_area_sqm", minLandArea);
        if (amenities) params.set("amenities", amenities);
        if (currencyFilter) params.set("currency", currencyFilter.toUpperCase());
        if (agentFilter) params.set("agent_id", agentFilter);
        if (agencyFilter) params.set("agency_id", agencyFilter);
        if (listedAfter) params.set("listed_after", new Date(listedAfter).toISOString());
        params.set("sort", sortOrder);
        params.set("limit", "20");
        params.set("offset", String(requestedOffset));
      }
      const [listingResult, searchResult, savedResult, recentResult, leadResult, viewingResult, offerResult, dealResult, leaseResult, leaseRenewalResult, leaseRenewalOfferResult, rentScheduleResult, tenantResult, maintenanceResult, managementResult, crmResult, marketResult, documentResult, conversationResult, agentProfileResult, agencyInventoryResult, mapResult, capabilityResult, workspaceResult, sourceResult, countryResult, developmentResult, externalResult] = await Promise.all([
        api<{ listings: Listing[]; total?: number }>(`/api/real-estate/listings${params.size ? `?${params}` : ""}`),
        loadOptional<{ searches: SavedSearch[] }>("/api/real-estate/saved-searches", { searches: [] }),
        loadOptional<{ saved_properties: SavedProperty[] }>("/api/real-estate/saved-properties", { saved_properties: [] }),
        loadOptional<{ recently_viewed: Array<{ listing: Listing; viewed_at: string | null }> }>("/api/real-estate/recently-viewed", { recently_viewed: [] }),
        loadOptional<{ leads: Lead[] }>("/api/real-estate/leads", { leads: [] }),
        loadOptional<{ viewings: Viewing[] }>("/api/real-estate/viewings", { viewings: [] }),
        loadOptional<{ offers: Offer[] }>("/api/real-estate/offers", { offers: [] }),
        loadOptional<{ deals: Deal[] }>("/api/real-estate/deals", { deals: [] }),
        loadOptional<{ leases: Lease[] }>("/api/real-estate/leases", { leases: [] }),
        loadOptional<{ renewals: LeaseRenewal[] }>("/api/real-estate/leases/renewals?days=90", { renewals: [] }),
        loadOptional<{ offers: LeaseRenewalOffer[] }>("/api/real-estate/renewal-offers", { offers: [] }),
        loadOptional<{ schedules: RentSchedule[] }>("/api/real-estate/rent-schedules", { schedules: [] }),
        loadOptional<{ tenants: PropertyTenant[] }>("/api/real-estate/tenants", { tenants: [] }),
        loadOptional<{ maintenance: MaintenanceRequest[] }>("/api/real-estate/maintenance", { maintenance: [] }),
        loadOptional<{ summary: Record<string, number> | null }>("/api/real-estate/property-management/summary", { summary: null }),
        loadOptional<{ summary: Record<string, unknown> | null }>("/api/real-estate/crm/dashboard", { summary: null }),
        loadOptional<{ market: Record<string, unknown> | null }>("/api/real-estate/market-intelligence", { market: null }),
        loadOptional<{ documents: PropertyDocument[] }>("/api/real-estate/documents", { documents: [] }),
        loadOptional<{ conversations: PropertyConversation[] }>("/api/real-estate/conversations", { conversations: [] }),
        loadOptional<{ profile: AgentProfile | null }>("/api/real-estate/agents/me/profile", { profile: null }),
        loadOptional<{ inventory: Record<string, unknown> | null }>("/api/real-estate/agency/inventory", { inventory: null }),
        loadOptional<{ markers: Array<Record<string, unknown>> }>("/api/real-estate/map/listings", { markers: [] }),
        api<RealEstateCapabilities>("/api/real-estate/capabilities"),
        api<RealEstateWorkspaces>("/api/real-estate/account/workspaces"),
        loadOptional<{ sources: Array<Record<string, unknown>> }>("/api/real-estate/discover/sources", { sources: [] }),
        loadOptional<{ countries: Array<Record<string, unknown>> }>("/api/real-estate/discover/countries", { countries: [] }),
        loadOptional<{ developments: Array<Record<string, unknown>> }>("/api/real-estate/discover/developments", { developments: [] }),
        loadOptional<{ results: Array<Record<string, unknown>> }>("/api/real-estate/discover/external-results", { results: [] }),
      ]);
      if (version !== loadVersion.current) return;
      setListings(listingResult.listings || []);
      if (requestedSection === "discover") setListingTotal(listingResult.total ?? listingResult.listings.length);
      setSearches(searchResult.searches || []);
      setSavedProperties(savedResult.saved_properties || []);
      setRecentlyViewed(recentResult.recently_viewed || []);
      setLeads(leadResult.leads || []);
      setViewings(viewingResult.viewings || []);
      setOffers(offerResult.offers || []);
      setDeals(dealResult.deals || []);
      setLeases(leaseResult.leases || []);
      setLeaseRenewals(leaseRenewalResult.renewals || []);
      setLeaseRenewalOffers(leaseRenewalOfferResult.offers || []);
      setRentSchedules(rentScheduleResult.schedules || []);
      setTenants(tenantResult.tenants || []);
      setMaintenanceRequests(maintenanceResult.maintenance || []);
      setManagementSummary(managementResult.summary || null);
      setCrmSummary(crmResult.summary || null);
      setMarketData(marketResult.market || null);
      setPropertyDocuments(documentResult.documents || []);
      setPropertyConversations(conversationResult.conversations || []);
      setAgentProfile(agentProfileResult.profile || null);
      setAgentLicense(agentProfileResult.profile?.license_number || "");
      setAgentBio(agentProfileResult.profile?.bio || "");
      setAgentSpecializations((agentProfileResult.profile?.specializations || []).join(", "));
      setAgencyInventory(agencyInventoryResult.inventory || null);
      setMapMarkers(mapResult.markers || []);
      setCapabilities(capabilityResult);
      setWorkspaces(workspaceResult);
      setDiscoverSources(sourceResult.sources || []);
      setDiscoverCountries(countryResult.countries || []);
      setDevelopments(developmentResult.developments || []);
      setExternalResults(externalResult.results || []);
      if (optionalLoadErrors.length > 0) {
        const shownErrors = optionalLoadErrors.slice(0, 3).join("; ");
        const remainingErrors = optionalLoadErrors.length - 3;
        onToast(
          `Some Real Estate data could not be loaded: ${shownErrors}${remainingErrors > 0 ? `; and ${remainingErrors} more error(s)` : ""}`,
          true,
        );
      }
      if (capabilityResult.organization_id && capabilityResult.capabilities.can_manage_agency) {
        const memberResult = await api<{ members: OrganizationMember[] }>(
          `/api/organizations/${capabilityResult.organization_id}/members`,
        );
        if (version !== loadVersion.current) return;
        setOrganizationMembers(memberResult.members || []);
      } else {
        setOrganizationMembers([]);
      }
      if (capabilityResult.capabilities.can_moderate_listings) {
        const reviewResult = await api<{ listings: Listing[] }>("/api/real-estate/review-queue");
        if (version !== loadVersion.current) return;
        setReviewQueue(reviewResult.listings || []);
      } else {
        setReviewQueue([]);
      }
      if (capabilityResult.capabilities.can_review_verifications) {
        const verificationResult = await api<{ verifications: PropertyVerification[] }>(
          "/api/real-estate/verification-queue",
        );
        if (version !== loadVersion.current) return;
        setVerificationQueue(verificationResult.verifications || []);
      } else {
        setVerificationQueue([]);
      }
    } catch (error) {
      if (version === loadVersion.current) {
        onToast(error instanceof Error ? error.message : String(error), true);
      }
    } finally {
      if (version === loadVersion.current) setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (!selectedDevelopmentId) {
      setDevelopmentUnits([]);
      return;
    }
    let active = true;
    api<{ units: Array<Record<string, unknown>> }>(
      `/api/real-estate/discover/developments/${selectedDevelopmentId}/units`,
    )
      .then((result) => {
        if (active) setDevelopmentUnits(result.units || []);
      })
      .catch(() => {
        if (active) setDevelopmentUnits([]);
      });
    return () => { active = false; };
  }, [selectedDevelopmentId]);

  useEffect(() => {
    const showTenantData = section === "tenant-portal"
      || (section === "overview" && workspaces?.active_role === "tenant");
    if (!showTenantData) {
      setTenantPortalLeases([]);
      return;
    }
    let active = true;
    setTenantPortalLoading(true);
    setTenantPortalError("");
    api<{ leases: TenantPortalLease[]; history_truncated: boolean }>(
      "/api/real-estate/tenant/portal",
    )
      .then((result) => {
        if (!active) return;
        setTenantPortalLeases(result.leases || []);
        setTenantPortalHistoryTruncated(result.history_truncated);
      })
      .catch((error) => {
        if (active) {
          setTenantPortalError(error instanceof Error ? error.message : String(error));
        }
      })
      .finally(() => {
        if (active) setTenantPortalLoading(false);
      });
    return () => { active = false; };
  }, [section, tenantPortalRefresh, workspaces?.active_role]);

  useEffect(() => {
    if (
      capabilities
      && !capabilities.sections.includes(section)
      && !(section === "developments" && workspaces?.active_role === "developer")
    ) {
      setSection("overview");
      localStorage.setItem("jalora_real_estate_section", "overview");
    }
  }, [capabilities, section, workspaces?.active_role]);

  const selectSection = (nextSection: string) => {
    setSection(nextSection);
    localStorage.setItem("jalora_real_estate_section", nextSection);
  };

  const activeWorkspaceRole = workspaces?.active_role || "consumer";
  const workspaceRoleLabels: Record<string, string> = {
    consumer: "property seeker",
    tenant: "tenant",
    owner: "property owner",
    landlord: "landlord",
    property_manager: "property manager",
    agent: "agent",
    agency: "agency",
    developer: "developer",
    investor: "investor",
  };
  const overviewCards = activeWorkspaceRole === "tenant"
    ? [
      {
        label: "Linked leases",
        value: tenantPortalLoading || tenantPortalError ? "—" : tenantPortalLeases.length,
        section: "tenant-portal",
      },
      {
        label: "Rent periods with a balance",
        value: tenantPortalLoading || tenantPortalError
          ? "—"
          : tenantPortalLeases.flatMap((lease) => lease.schedules)
            .filter((schedule) => schedule.balance > 0).length,
        section: "tenant-portal",
      },
    ]
    : ["owner", "landlord", "property_manager"].includes(activeWorkspaceRole)
      ? [
        {
          label: "Active leases",
          value: managementSummary?.active_leases ?? "—",
          section: "property-management",
        },
        {
          label: "Overdue rent records",
          value: managementSummary?.overdue_rent_records ?? "—",
          section: "property-management",
        },
        {
          label: "Open maintenance requests",
          value: managementSummary?.open_maintenance_requests ?? "—",
          section: "property-management",
        },
        {
          label: "Total leases",
          value: managementSummary?.lease_count ?? "—",
          section: "property-management",
        },
      ]
      : ["agent", "agency"].includes(activeWorkspaceRole)
        ? [
          { label: "Leads", value: leads.length, section: "leads" },
          { label: "Viewings", value: viewings.length, section: "viewings" },
          { label: "Offers", value: offers.length, section: "transactions" },
          { label: "Deals", value: deals.length, section: "transactions" },
        ]
        : activeWorkspaceRole === "developer"
          ? [
            { label: "Developments", value: developments.length, section: "developments" },
            { label: "Available developments", value: developments.filter((item) => item.status === "selling" || item.status === "launching").length, section: "developments" },
            { label: "Sales enquiries", value: leads.length, section: "leads" },
            { label: "Viewings", value: viewings.length, section: "viewings" },
          ]
          : activeWorkspaceRole === "investor"
            ? [
              { label: "Saved opportunities", value: savedProperties.length, section: "saved-properties" },
              { label: "Saved searches", value: searches.length, section: "saved-searches" },
              { label: "Transactions", value: deals.length, section: "transactions" },
              { label: "Market insights", value: marketData ? "Ready" : "—", section: "market-intelligence" },
            ]
        : [
          { label: "Saved properties", value: savedProperties.length, section: "saved-properties" },
          { label: "Saved searches", value: searches.length, section: "saved-searches" },
          { label: "Recently viewed", value: recentlyViewed.length, section: "discover" },
        ];

  const createTenantInvitation = async (lease: Lease) => {
    setTenantInvitationLoadingId(lease.id);
    try {
      const invitation = await api<TenantInvitation>(
        `/api/real-estate/leases/${lease.id}/tenant-invitation`,
        { method: "POST" },
      );
      setTenantInvitations((current) => ({ ...current, [lease.id]: invitation }));
      onToast("One-time tenant portal code created. Share it directly with the intended tenant.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setTenantInvitationLoadingId(null);
    }
  };

  const unlinkTenantAccount = async (lease: Lease) => {
    if (!window.confirm(`Revoke tenant portal access for ${lease.tenant_name}?`)) return;
    try {
      await api(`/api/real-estate/leases/${lease.id}/tenant-account`, {
        method: "DELETE",
      });
      setTenantInvitations((current) => {
        const next = { ...current };
        delete next[lease.id];
        return next;
      });
      onToast("Tenant portal access revoked. You can issue a new invitation.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const claimTenantInvitation = async (event: React.FormEvent) => {
    event.preventDefault();
    const token = tenantClaimToken.trim();
    if (!token) {
      onToast("Enter the tenant invitation code.", true);
      return;
    }
    setTenantClaiming(true);
    try {
      await api("/api/real-estate/tenant/claim", {
        method: "POST",
        body: { token },
      });
      setTenantClaimToken("");
      setTenantPortalRefresh((current) => current + 1);
      onToast("Lease linked to your tenant portal.");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setTenantClaiming(false);
    }
  };

  const switchRealEstateWorkspace = async (role: string) => {
    if (!workspaces) return;
    try {
      const result = await api<RealEstateWorkspaces>("/api/real-estate/account/workspaces", {
        method: "PUT",
        body: {
          roles: workspaces.roles.includes(role)
            ? workspaces.roles
            : [...workspaces.roles, role],
          preferred_role: role,
          onboarding_complete: true,
        },
      });
      setWorkspaces(result);
      const nextSection = role === "consumer"
        ? "discover"
        : role === "tenant"
          ? "tenant-portal"
          : role === "developer"
            ? "developments"
            : "overview";
      setSection(nextSection);
      localStorage.setItem("jalora_real_estate_section", nextSection);
      setListingOffset(0);
      onToast(`Workspace changed to ${WORKSPACE_LABELS[role] || role.replace(/_/g, " ")}`);
      await load(0, nextSection);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const openPersonaWorkspace = async (role: string, nextSection: string) => {
    if (!workspaces) return;
    const roles = workspaces.roles.includes(role)
      ? workspaces.roles
      : [...workspaces.roles, role];
    try {
      const result = await api<RealEstateWorkspaces>("/api/real-estate/account/workspaces", {
        method: "PUT",
        body: {
          roles,
          preferred_role: role,
          onboarding_complete: true,
        },
      });
      setWorkspaces(result);
      setSection(nextSection);
      localStorage.setItem("jalora_real_estate_section", nextSection);
      setListingOffset(0);
      onToast(`Opened ${WORKSPACE_LABELS[role] || role.replace(/_/g, " ")} workspace`);
      await load(0, nextSection);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const saveRealEstateOnboarding = async (rolesOverride?: string[]) => {
    const selectedRoles = rolesOverride || onboardingRoles;
    if (selectedRoles.length === 0) {
      onToast("Choose at least one way to use Real Estate.", true);
      return;
    }
    const preferredRole = selectedRoles.includes(onboardingPreferredRole)
      ? onboardingPreferredRole
      : selectedRoles[0];
    try {
      const result = await api<RealEstateWorkspaces>("/api/real-estate/account/workspaces", {
        method: "PUT",
        body: {
          roles: selectedRoles,
          preferred_role: preferredRole,
          onboarding_complete: true,
        },
      });
      setWorkspaces(result);
      onToast("Real Estate workspaces saved");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const openProperty = async (listingId: string) => {
    setDetailLoading(true);
    setSelectedProperty(null);
    try {
      const [result, similarResult] = await Promise.all([
        api<{ listing: Listing }>(`/api/real-estate/listings/${listingId}`),
        api<{ similar: Listing[] }>(`/api/real-estate/listings/${listingId}/similar`).catch(() => ({ similar: [] })),
      ]);
      setSelectedProperty(result.listing);
      setSimilarProperties(similarResult.similar || []);
      setDetailName("");
      setDetailEmail("");
      setDetailPhone("");
      setDetailViewingAt("");
      setDetailLeadId(null);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setDetailLoading(false);
    }
  };

  const shareProperty = async () => {
    if (!selectedProperty) return;
    const url = `${window.location.origin}${window.location.pathname}#real-estate-listing-${selectedProperty.id}`;
    try {
      if (navigator.share) {
        await navigator.share({
          title: selectedProperty.title,
          text: `${selectedProperty.title} — ${selectedProperty.currency} ${selectedProperty.price ?? "price not provided"}`,
          url,
        });
      } else if (navigator.clipboard) {
        await navigator.clipboard.writeText(url);
        onToast("Property link copied");
      } else {
        onToast("Sharing is unavailable in this browser.", true);
      }
    } catch (error) {
      if ((error as DOMException).name !== "AbortError") {
        onToast(error instanceof Error ? error.message : String(error), true);
      }
    }
  };

  const sendPropertyEnquiry = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedProperty || !detailName.trim() || (!detailEmail.trim() && !detailPhone.trim())) {
      onToast("Enter your name and an email address or phone number.", true);
      return;
    }
    try {
      const result = await api<{ lead: { id: string } }>("/api/real-estate/leads", {
        method: "POST",
        body: {
          listing_id: selectedProperty.id,
          name: detailName.trim(),
          email: detailEmail.trim(),
          phone: detailPhone.trim(),
        },
      });
      setDetailLeadId(result.lead.id);
      onToast("Enquiry recorded in the listing owner's Jalora workspace; delivery is not confirmed.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const saveListingTransactionRoute = async (
    event: React.FormEvent<HTMLFormElement>,
    listing: Listing,
  ) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const jaloraAuthorized = formData.get("jalora_transaction_authorized") === "on";
    const sourceUrl = String(formData.get("source_url") || "").trim();
    try {
      await api(`/api/real-estate/listings/${listing.id}`, {
        method: "PATCH",
        body: {
          jalora_transaction_authorized: jaloraAuthorized,
          source_url: sourceUrl,
        },
      });
      onToast("Transaction routing saved");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const submitExternalPropertyEnquiry = async (
    event: React.FormEvent<HTMLFormElement>,
    recordId: string,
  ) => {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    if (!String(formData.get("email") || "").trim() && !String(formData.get("phone") || "").trim()) {
      onToast("Provide an email address or phone number so the provider can respond.", true);
      return;
    }
    try {
      await api(`/api/real-estate/discover/external-results/${recordId}/enquiry`, {
        method: "POST",
        body: {
          name: String(formData.get("name") || "").trim(),
          email: String(formData.get("email") || "").trim(),
          phone: String(formData.get("phone") || "").trim(),
          message: String(formData.get("message") || "").trim(),
        },
      });
      onToast("Enquiry recorded in the provider's Jalora workspace; delivery is not confirmed.");
      form.reset();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const requestPropertyViewing = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedProperty || !detailLeadId || !detailViewingAt) {
      onToast("Submit an enquiry and choose a date and time before requesting a viewing.", true);
      return;
    }
    try {
      await api("/api/real-estate/viewings", {
        method: "POST",
        body: {
          listing_id: selectedProperty.id,
          lead_id: detailLeadId,
          scheduled_at: new Date(detailViewingAt).toISOString(),
        },
      });
      setDetailViewingAt("");
      onToast("Viewing request recorded; owner notification is not confirmed.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const updateViewingStatus = async (viewingId: string, status: "confirmed" | "cancelled") => {
    try {
      await api(`/api/real-estate/viewings/${viewingId}`, {
        method: "PATCH",
        body: { status },
      });
      onToast(`Viewing ${status}`);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const loadListingVerifications = async (listingId: string) => {
    setVerificationListingId(listingId);
    if (!listingId) {
      setListingVerifications([]);
      setVerificationDocuments([]);
      return;
    }
    setVerificationLoading(true);
    try {
      const [verificationResult, documentResult] = await Promise.all([
        api<{ verifications: PropertyVerification[] }>(
          `/api/real-estate/listings/${listingId}/verifications`,
        ),
        api<VerificationDocument[]>("/api/documents"),
      ]);
      setListingVerifications(verificationResult.verifications || []);
      setVerificationDocuments(documentResult.filter((document) => document.status === "ready"));
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setVerificationLoading(false);
    }
  };

  const submitVerification = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!verificationListingId || verificationDescription.trim().length < 10) {
      onToast("Choose a listing and describe the supporting evidence (at least 10 characters).", true);
      return;
    }
    try {
      await api(`/api/real-estate/listings/${verificationListingId}/verifications`, {
        method: "POST",
        body: {
          verification_type: verificationType,
          evidence_description: verificationDescription.trim(),
          evidence_document_ids: selectedVerificationDocumentIds,
        },
      });
      setVerificationDescription("");
      setSelectedVerificationDocumentIds([]);
      onToast("Verification request submitted for human review");
      await Promise.all([loadListingVerifications(verificationListingId), load()]);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const resubmitVerification = async (verificationId: string) => {
    if (verificationDescription.trim().length < 10) {
      onToast("Describe the additional evidence (at least 10 characters).", true);
      return;
    }
    try {
      await api(`/api/real-estate/verifications/${verificationId}/resubmit`, {
        method: "POST",
        body: {
          evidence_description: verificationDescription.trim(),
          evidence_document_ids: selectedVerificationDocumentIds,
        },
      });
      setVerificationDescription("");
      setSelectedVerificationDocumentIds([]);
      onToast("Additional evidence submitted");
      await Promise.all([loadListingVerifications(verificationListingId), load()]);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const reviewVerification = async (verification: PropertyVerification) => {
    const status = verificationStatuses[verification.id] || "IN_REVIEW";
    const note = verificationNotes[verification.id]?.trim() || "";
    if (note.length < 5) {
      onToast("Add an explanation for the verification decision.", true);
      return;
    }
    try {
      await api(`/api/real-estate/verifications/${verification.id}`, {
        method: "PATCH",
        body: { status, note },
      });
      setVerificationNotes((current) => ({ ...current, [verification.id]: "" }));
      onToast(`Verification marked ${status.toLowerCase().replace(/_/g, " ")}`);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const downloadVerificationEvidence = async (verificationId: string, document: VerificationDocument) => {
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/verifications/${verificationId}/evidence/${document.id}`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Evidence download failed (${response.status}).`);
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = document.filename;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const transitionListing = async (listingId: string, status: Listing["status"], note = "") => {
    if ((status === "approved" || status === "rejected") && !note.trim()) {
      onToast("Add an explanation before making a review decision.", true);
      return;
    }
    setTransitioningId(listingId);
    try {
      await api(`/api/real-estate/listings/${listingId}/transition`, {
        method: "POST",
        body: { status, note },
      });
      setReviewNote("");
      onToast(`Listing moved to ${status.replace(/_/g, " ")}`);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setTransitioningId(null);
    }
  };

  const myListings = listings.filter((listing) => capabilities?.organization_id
    ? listing.organization_id === capabilities.organization_id
    : listing.user_id === capabilities?.user_id);
  useEffect(() => {
    if (!verificationListingId && myListings.length > 0) {
      setVerificationListingId(myListings[0].id);
    }
  }, [verificationListingId, listings, capabilities]);
  useEffect(() => {
    if (section === "verification-center" && verificationListingId) {
      void loadListingVerifications(verificationListingId);
    }
  }, [section, verificationListingId]);

  const renderListings = (
    rows: Listing[],
    emptyMessage: string,
    showTransitions = false,
    showSaveActions = false,
    showDetails = false,
  ) => loading ? (
    <p style={{ color: "var(--text-dim)" }}>Loading listings...</p>
  ) : (
    <div style={viewMode === "grid"
      ? { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 12 }
      : { display: "grid", gridTemplateColumns: "1fr", gap: 12 }}>
      {rows.map((listing) => (
        <div key={listing.id} className="re-property-card" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, background: "var(--bg-2)", overflow: "hidden" }}>
          {listing.media_urls?.[0] ? (
            isVideoMedia(listing.media_urls[0]) ? (
              <video
                src={listing.media_urls[0].startsWith("/api/") ? mediaUrl(listing.media_urls[0]) : listing.media_urls[0]}
                aria-label={`${listing.title} property video`}
                controls
                preload="metadata"
                playsInline
                style={{ width: "calc(100% + 28px)", height: 190, margin: "-14px -14px 12px", objectFit: "cover", display: "block", background: "#000" }}
              />
            ) : (
              <img
                src={listing.media_urls[0].startsWith("/api/") ? mediaUrl(listing.media_urls[0]) : listing.media_urls[0]}
                alt={`${listing.title} property photograph`}
                loading="lazy"
                style={{ width: "calc(100% + 28px)", height: 190, margin: "-14px -14px 12px", objectFit: "cover", display: "block" }}
              />
            )
          ) : (
            <div style={{ width: "calc(100% + 28px)", height: 190, margin: "-14px -14px 12px", display: "grid", placeItems: "center", background: "var(--bg-3)", color: "var(--text-dim)", borderBottom: "1px solid var(--border)", fontSize: 12 }}>
              Photographs unavailable
            </div>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
            <strong>{listing.title}</strong>
            <span style={{ fontSize: 11, color: "var(--text-dim)" }}>{listing.status}</span>
          </div>
          <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "8px 0" }}>
            {[listing.city, listing.locality].filter(Boolean).join(", ") || "Location not set"}
          </p>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <span>{listing.currency} {listing.price != null ? listing.price.toLocaleString() : "Price not set"}</span>
            <span>{listing.verification_status}</span>
          </div>
          {showSaveActions && (
            <button
              className="btn"
              type="button"
              style={{ marginTop: 10 }}
              disabled={savingPropertyId === listing.id}
              onClick={() => void saveProperty(listing.id)}
            >
              {savedProperties.some((item) => item.listing_id === listing.id) ? "Remove saved property" : "Save property"}
            </button>
          )}
          {showDetails && (
            <button className="btn" type="button" style={{ marginTop: 10 }} onClick={() => void openProperty(listing.id)}>
              View details
            </button>
          )}
          {showTransitions && capabilities?.capabilities.can_manage_listings && (
            <form
              key={`${listing.id}-${listing.updated_at || listing.status}`}
              onSubmit={(event) => void saveListingTransactionRoute(event, listing)}
              style={{ display: "grid", gap: 6, marginTop: 10, padding: 10, border: "1px solid var(--border)", borderRadius: 8 }}
            >
              <label style={{ display: "flex", gap: 8, alignItems: "start", fontSize: 12 }}>
                <input
                  type="checkbox"
                  name="jalora_transaction_authorized"
                  defaultChecked={listing.jalora_transaction_authorized === true}
                />
                <span>I authorize Jalora to record enquiries and viewing requests for this listing. Offers are recorded by the listing owner or agency; Jalora does not process property payments.</span>
              </label>
              <input
                type="url"
                name="source_url"
                aria-label={`Owner-approved external listing URL for ${listing.title}`}
                placeholder="Owner-approved HTTPS listing URL (if not using Jalora)"
                defaultValue={listing.source_url || ""}
                pattern="https://.+"
              />
              <button className="btn" type="submit">Save transaction route</button>
            </form>
          )}
          {showTransitions && capabilities?.capabilities.can_manage_listings && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 10 }}>
              {listing.status === "draft" && (
                <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "pending_review")}>Submit for review</button>
              )}
              {listing.status === "pending_review" && capabilities.capabilities.can_moderate_listings && (
                <>
                  <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "approved", reviewNote)}>Approve</button>
                  <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "rejected", reviewNote)}>Reject</button>
                </>
              )}
              {listing.status === "approved" && (
                <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "active")}>Publish</button>
              )}
              {listing.status === "active" && (
                <>
                  <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "paused")}>Pause</button>
                  <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "sold")}>Mark sold</button>
                  <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "rented")}>Mark rented</button>
                </>
              )}
              {listing.status === "paused" && (
                <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "active")}>Republish</button>
              )}
              {(listing.status === "rejected" || listing.status === "expired") && (
                <button className="btn" disabled={transitioningId === listing.id} onClick={() => void transitionListing(listing.id, "archived")}>Archive</button>
              )}
              {listing.status === "pending_review" && !capabilities.capabilities.can_moderate_listings && (
                <span style={{ color: "var(--text-dim)", fontSize: 12 }}>Awaiting review</span>
              )}
              <label className="btn" style={{ cursor: mediaUploadId === listing.id ? "wait" : "pointer" }}>
                {mediaUploadId === listing.id ? "Uploading…" : "Upload photos or video"}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp,video/mp4,video/webm"
                  disabled={mediaUploadId === listing.id}
                  style={{ display: "none" }}
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void uploadListingMedia(listing.id, file);
                    event.currentTarget.value = "";
                  }}
                />
              </label>
            </div>
          )}
        </div>
      ))}
      {rows.length === 0 && <p style={{ color: "var(--text-dim)" }}>{emptyMessage}</p>}
    </div>
  );
  const comparisonRows: Array<{ label: string; value: (listing: Listing) => string }> = [
    { label: "Price", value: (item) => item.price == null ? "Not provided" : `${item.currency} ${item.price.toLocaleString()}` },
    { label: "Location", value: (item) => [item.city, item.locality].filter(Boolean).join(", ") || "Not provided" },
    { label: "Property type", value: (item) => item.property_type || "Not provided" },
    { label: "Listing purpose", value: (item) => item.listing_type || "Not provided" },
    { label: "Status", value: (item) => item.status || "Not provided" },
    { label: "Bedrooms", value: (item) => item.bedrooms == null ? "Not provided" : String(item.bedrooms) },
    { label: "Bathrooms", value: (item) => item.bathrooms == null ? "Not provided" : String(item.bathrooms) },
    { label: "Area", value: (item) => item.area_sqm == null ? "Not provided" : `${item.area_sqm} m²` },
    { label: "Amenities", value: (item) => item.amenities?.length ? item.amenities.join(", ") : "Not provided" },
    { label: "Verification", value: (item) => item.verification_status || "Not provided" },
  ];
  const selectedPropertyImages = selectedProperty?.media_urls?.filter(
    (url) => url.startsWith("https://") || url.startsWith("http://") || url.startsWith("/"),
  ) || [];

  const createListing = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!title.trim()) {
      onToast("Enter a listing title", true);
      return;
    }
    setCreating(true);
    try {
      await api("/api/real-estate/listings", {
        method: "POST",
        body: {
          title: title.trim(),
          listing_type: listingType || "sale",
          property_type: "residential",
          status: "draft",
          country: "KE",
          currency: "KES",
          city: city.trim(),
          price: price ? Number(price) : null,
          bedrooms: bedrooms ? Number(bedrooms) : null,
          bathrooms: bathrooms ? Number(bathrooms) : null,
          area_sqm: areaSqm ? Number(areaSqm) : null,
          land_area_sqm: landAreaSqm ? Number(landAreaSqm) : null,
          furnishing_status: furnishingStatus || "",
          jalora_transaction_authorized: jaloraTransactionAuthorized,
          source_url: ownerApprovedSourceUrl.trim(),
        },
      });
      setTitle("");
      setPrice("");
      setBathrooms("");
      setAreaSqm("");
      setLandAreaSqm("");
      setFurnishingStatus("");
      setJaloraTransactionAuthorized(false);
      setOwnerApprovedSourceUrl("");
      onToast("Listing created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setCreating(false);
    }
  };

  const uploadListingMedia = async (listingId: string, file: File) => {
    setMediaUploadId(listingId);
    try {
      const form = new FormData();
      form.append("file", file);
      const response = await authenticatedFetch(
        `/api/real-estate/listings/${listingId}/media`,
        { method: "POST", body: form },
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Property media upload failed (${response.status}).`);
      }
      onToast("Property media uploaded");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setMediaUploadId(null);
    }
  };

  const deleteListingMedia = async (listingId: string, mediaUrl: string) => {
    const filename = mediaUrl.split("/").pop();
    if (!filename) return;
    try {
      await api(`/api/real-estate/listings/${listingId}/media/${encodeURIComponent(filename)}`, {
        method: "DELETE",
      });
      onToast("Property media removed");
      await openProperty(listingId);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const saveSearch = async () => {
    try {
      await api("/api/real-estate/saved-searches", {
        method: "POST",
        body: {
          name: city.trim() ? `Properties in ${city.trim()}` : "All properties",
          filters: {
            city: city.trim(),
            listing_type: listingType || null,
            property_type: propertyType || null,
            min_price: minPrice ? Number(minPrice) : null,
            max_price: maxPrice ? Number(maxPrice) : null,
            bedrooms: bedrooms ? Number(bedrooms) : null,
            sort: sortOrder,
          },
        },
      });
      onToast("Search saved");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const saveProperty = async (listingId: string) => {
    setSavingPropertyId(listingId);
    try {
      const alreadySaved = savedProperties.some((item) => item.listing_id === listingId);
      if (alreadySaved) {
        await api(`/api/real-estate/saved-properties/${listingId}`, { method: "DELETE" });
        setCompareIds((current) => current.filter((id) => id !== listingId));
        setComparison((current) => current.filter((item) => item.id !== listingId));
        onToast("Property removed from saved properties");
      } else {
        await api("/api/real-estate/saved-properties", {
          method: "POST",
          body: { listing_id: listingId },
        });
        onToast("Property saved");
      }
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setSavingPropertyId(null);
    }
  };

  const updateSavedPropertyLocally = (
    listingId: string,
    field: "collection" | "note",
    value: string,
  ) => {
    setSavedProperties((current) => current.map((item) => item.listing_id === listingId
      ? { ...item, [field]: value }
      : item));
  };

  const persistSavedProperty = async (item: SavedProperty) => {
    try {
      await api(`/api/real-estate/saved-properties/${item.listing_id}`, {
        method: "PATCH",
        body: { collection: item.collection, note: item.note },
      });
      onToast("Saved property updated");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const compareSavedProperties = async () => {
    if (compareIds.length < 2 || compareIds.length > 5) {
      onToast("Select between two and five properties to compare.", true);
      return;
    }
    const params = new URLSearchParams({ listing_ids: compareIds.join(",") });
    try {
      const result = await api<{ listings: Listing[] }>(`/api/real-estate/compare?${params}`);
      setComparison(result.listings || []);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createLead = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!leadName.trim()) {
      onToast("Enter a lead name", true);
      return;
    }
    try {
      await api("/api/real-estate/leads", {
        method: "POST",
        body: {
          listing_id: leadListingId || null,
          name: leadName.trim(),
          email: leadEmail.trim(),
        },
      });
      setLeadName("");
      setLeadEmail("");
      setLeadListingId("");
      onToast("Lead created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const updateLeadStage = async (lead: Lead) => {
    const stage = leadStageDrafts[lead.id] ?? lead.stage;
    const lostReason = leadLostReasonDrafts[lead.id] ?? lead.lost_reason ?? "";
    setSavingLeadStageId(lead.id);
    try {
      const result = await api<{ lead: Lead }>(`/api/real-estate/leads/${lead.id}`, {
        method: "PATCH",
        body: {
          stage,
          ...(stage === "lost" ? { lost_reason: lostReason.trim() } : {}),
        },
      });
      setLeads((current) => current.map((item) =>
        item.id === lead.id ? { ...item, ...result.lead } : item,
      ));
      setLeadStageDrafts((current) => ({ ...current, [lead.id]: result.lead.stage }));
      setLeadLostReasonDrafts((current) => ({
        ...current,
        [lead.id]: result.lead.lost_reason || "",
      }));
      onToast("Lead stage updated");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setSavingLeadStageId(null);
    }
  };

  const loadLeadActivities = async (leadId: string) => {
    try {
      const result = await api<{ activities: LeadActivity[] }>(
        `/api/real-estate/leads/${leadId}/activities`,
      );
      setLeadActivities((current) => ({ ...current, [leadId]: result.activities || [] }));
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const logLeadActivity = async (event: React.FormEvent, leadId: string) => {
    event.preventDefault();
    const content = (activityDrafts[leadId] || "").trim();
    if (!content) {
      onToast("Enter a follow-up note before logging it.", true);
      return;
    }
    try {
      const result = await api<{ activity: LeadActivity }>(
        `/api/real-estate/leads/${leadId}/activities`,
        {
          method: "POST",
          body: {
            activity_type: activityTypes[leadId] || "note",
            content,
          },
        },
      );
      setLeadActivities((current) => ({
        ...current,
        [leadId]: [result.activity, ...(current[leadId] || [])],
      }));
      setExpandedLeadActivities((current) => ({ ...current, [leadId]: true }));
      setActivityDrafts((current) => ({ ...current, [leadId]: "" }));
      onToast("Follow-up logged");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const scheduleLeadFollowUp = async (event: React.FormEvent, leadId: string) => {
    event.preventDefault();
    const scheduledAt = followUpDrafts[leadId];
    if (!scheduledAt || Number.isNaN(new Date(scheduledAt).getTime())) {
      onToast("Choose a valid date and time for the follow-up.", true);
      return;
    }
    try {
      const result = await api<{ lead: Lead }>(`/api/real-estate/leads/${leadId}`, {
        method: "PATCH",
        body: { follow_up_at: new Date(scheduledAt).toISOString() },
      });
      setLeads((current) => current.map((lead) => lead.id === leadId
        ? { ...lead, follow_up_at: result.lead.follow_up_at }
        : lead));
      setFollowUpDrafts((current) => ({ ...current, [leadId]: "" }));
      onToast("Follow-up scheduled");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createViewing = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!viewingListingId || !viewingAt) {
      onToast("Select a listing and viewing time", true);
      return;
    }
    try {
      await api("/api/real-estate/viewings", {
        method: "POST",
        body: {
          listing_id: viewingListingId,
          lead_id: viewingLeadId || null,
          scheduled_at: new Date(viewingAt).toISOString(),
        },
      });
      setViewingListingId("");
      setViewingLeadId("");
      setViewingAt("");
      onToast("Viewing scheduled");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createOffer = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!offerListingId || !offerBuyer.trim() || !offerAmount) {
      onToast("Select a listing and enter buyer and offer amount", true);
      return;
    }
    try {
      await api("/api/real-estate/offers", {
        method: "POST",
        body: {
          listing_id: offerListingId,
          lead_id: offerLeadId || null,
          buyer_name: offerBuyer.trim(),
          amount: Number(offerAmount),
          currency: "KES",
        },
      });
      setOfferListingId("");
      setOfferLeadId("");
      setOfferBuyer("");
      setOfferAmount("");
      onToast("Offer recorded");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const loadOfferHistory = async (offerId: string) => {
    try {
      const result = await api<{ history: OfferHistoryEvent[] }>(
        `/api/real-estate/offers/${offerId}/history`,
      );
      setOfferHistory((current) => ({ ...current, [offerId]: result.history || [] }));
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createDeal = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!dealListingId) {
      onToast("Select a listing", true);
      return;
    }
    try {
      await api("/api/real-estate/deals", {
        method: "POST",
        body: {
          listing_id: dealListingId,
          ...(dealOfferId ? { offer_id: dealOfferId } : {}),
        },
      });
      setDealListingId("");
      setDealOfferId("");
      onToast("Deal created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const loadDealDocuments = async (dealId: string) => {
    try {
      const result = await api<{ documents: DealDocument[] }>(
        `/api/real-estate/deals/${dealId}/documents`,
      );
      setDealDocuments((current) => ({ ...current, [dealId]: result.documents || [] }));
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createDealDocument = async (deal: Deal) => {
    if (!dealDocumentTitle.trim()) {
      onToast("Enter a title for the sale agreement draft.", true);
      return;
    }
    try {
      await api(`/api/real-estate/deals/${deal.id}/documents`, {
        method: "POST",
        body: {
          title: dealDocumentTitle.trim(),
          additional_terms: dealDocumentTerms.trim(),
        },
      });
      setDealDocumentTitle("");
      setDealDocumentTerms("");
      onToast("Sale agreement working draft created; it is not legal advice or a signed agreement.");
      await loadDealDocuments(deal.id);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const submitDealDocument = async (deal: Deal, document: DealDocument) => {
    try {
      await api(
        `/api/real-estate/deals/${deal.id}/documents/${document.id}/submit`,
        { method: "POST" },
      );
      onToast("Draft submitted for counterparty review.");
      await loadDealDocuments(deal.id);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const reviewDealDocument = async (
    deal: Deal,
    document: DealDocument,
    status: "approved" | "rejected",
  ) => {
    const note = dealDocumentReviewNotes[document.id]?.trim() || "";
    if (note.length < 5) {
      onToast("Enter at least five characters explaining the review decision.", true);
      return;
    }
    try {
      await api(
        `/api/real-estate/deals/${deal.id}/documents/${document.id}/review`,
        { method: "POST", body: { status, note } },
      );
      onToast(status === "approved" ? "Document review recorded." : "Document rejected; create a revised draft.");
      await loadDealDocuments(deal.id);
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const attachExecutedDealCopy = async (deal: Deal, document: DealDocument) => {
    const file = dealExecutedFiles[deal.id];
    if (!file) {
      onToast("Choose the signed PDF copy to attach.", true);
      return;
    }
    try {
      const upload = new FormData();
      upload.append("file", file);
      const response = await authenticatedFetch(
        `/api/real-estate/deals/${deal.id}/documents/${document.id}/executed-copy/upload`,
        {
          method: "POST",
          body: upload,
        },
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string }; detail?: string } | null;
        throw new Error(detail?.error?.message || detail?.detail || "Executed copy upload failed.");
      }
      setDealExecutedFiles((current) => ({ ...current, [deal.id]: null }));
      onToast("PDF attached as an executed copy; Jalora does not verify signatures or settlement.");
      await loadDealDocuments(deal.id);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const downloadExecutedDealCopy = async (deal: Deal, document: DealDocument) => {
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/deals/${deal.id}/documents/${document.id}/executed-copy`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string }; detail?: string } | null;
        throw new Error(detail?.error?.message || detail?.detail || "Executed copy download failed.");
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = "executed-sale-agreement.pdf";
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const transitionDeal = async (deal: Deal, status: "closing" | "closed") => {
    try {
      await api(`/api/real-estate/deals/${deal.id}`, {
        method: "PATCH",
        body: { status, stage_notes: status === "closed" ? "Parties recorded completion; settlement is not verified." : "Approved agreement; proceed with independently verified completion." },
      });
      onToast(status === "closed"
        ? "Deal marked complete based on the attached copy; funds and title transfer are not verified."
        : "Deal moved to closing.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createLease = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!leasePropertyId || !leaseTenantName.trim() || !leaseStart || !leaseEnd || !leaseRent) {
      onToast("Select a property, tenant, lease dates and rent amount.", true);
      return;
    }
    try {
      await api("/api/real-estate/leases", {
        method: "POST",
        body: {
          property_id: leasePropertyId,
          ...(leaseLeadId ? { lead_id: leaseLeadId } : {}),
          tenant_name: leaseTenantName.trim(),
          tenant_email: leaseTenantEmail.trim(),
          tenant_phone: leaseTenantPhone.trim(),
          start_date: new Date(leaseStart).toISOString(),
          end_date: new Date(leaseEnd).toISOString(),
          rent_amount: Number(leaseRent),
        },
      });
      setLeasePropertyId("");
      setLeaseLeadId("");
      setLeaseTenantName("");
      setLeaseTenantEmail("");
      setLeaseTenantPhone("");
      setLeaseStart("");
      setLeaseEnd("");
      setLeaseRent("");
      onToast("Lease record created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createLeaseRenewalOffer = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!renewalLeaseId || !renewalEnd || !renewalRent) {
      onToast("Select a lease and enter the proposed end date and rent.", true);
      return;
    }
    try {
      const lease = leases.find((item) => item.id === renewalLeaseId);
      await api(`/api/real-estate/leases/${renewalLeaseId}/renewal-offers`, {
        method: "POST",
        body: {
          end_date: new Date(renewalEnd).toISOString(),
          rent_amount: Number(renewalRent),
          currency: lease?.currency || "KES",
          rent_due_day: lease?.rent_due_day || 1,
          deposit_amount: 0,
          notes: renewalNote.trim(),
        },
      });
      setRenewalLeaseId("");
      setRenewalEnd("");
      setRenewalRent("");
      setRenewalNote("");
      onToast("Lease renewal offer sent");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const respondToLeaseRenewalOffer = async (offer: LeaseRenewalOffer, status: "accepted" | "rejected") => {
    try {
      await api(`/api/real-estate/leases/${offer.lease_id}/renewal-offers/${offer.id}/respond`, {
        method: "PATCH",
        body: {
          status,
          response_note: status === "accepted"
            ? "Tenant accepted the revised renewal terms."
            : "Tenant rejected the revised renewal terms.",
        },
      });
      onToast(status === "accepted" ? "Renewal accepted and lease terms updated" : "Renewal marked rejected");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createTenant = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!tenantName.trim()) {
      onToast("Enter tenant name.", true);
      return;
    }
    try {
      await api("/api/real-estate/tenants", {
        method: "POST",
        body: {
          name: tenantName.trim(),
          email: tenantEmail.trim(),
          phone: tenantPhone.trim(),
          property_id: tenantPropertyId || null,
          lease_id: tenantLeaseId || null,
        },
      });
      setTenantName("");
      setTenantEmail("");
      setTenantPhone("");
      setTenantPropertyId("");
      setTenantLeaseId("");
      onToast("Tenant record created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createRentSchedule = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!rentScheduleLeaseId || !rentScheduleStart || !rentScheduleEnd || !rentScheduleDue) {
      onToast("Select a lease and enter period and due dates.", true);
      return;
    }
    const lease = leases.find((item) => item.id === rentScheduleLeaseId);
    if (!lease) {
      onToast("Selected lease is unavailable.", true);
      return;
    }
    try {
      await api("/api/real-estate/rent-schedules", {
        method: "POST",
        body: {
          lease_id: rentScheduleLeaseId,
          period_start: new Date(rentScheduleStart).toISOString(),
          period_end: new Date(rentScheduleEnd).toISOString(),
          due_date: new Date(rentScheduleDue).toISOString(),
          amount_due: lease.rent_amount,
          currency: lease.currency,
        },
      });
      setRentScheduleLeaseId("");
      setRentScheduleStart("");
      setRentScheduleEnd("");
      setRentScheduleDue("");
      onToast("Rent schedule created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const recordRentPayment = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!rentPaymentScheduleId || !rentPaymentAmount) {
      onToast("Select a rent schedule and enter the recorded amount.", true);
      return;
    }
    const schedule = rentSchedules.find((item) => item.id === rentPaymentScheduleId);
    if (!schedule) {
      onToast("Selected rent schedule is unavailable.", true);
      return;
    }
    try {
      await api("/api/real-estate/rent-payments", {
        method: "POST",
        body: {
          schedule_id: rentPaymentScheduleId,
          amount: Number(rentPaymentAmount),
          currency: schedule.currency,
          payment_kind: "manual_recorded",
          paid_at: new Date().toISOString(),
          notes: "Manual payment record; not provider-confirmed.",
        },
      });
      setRentPaymentScheduleId("");
      setRentPaymentAmount("");
      onToast("Payment recorded as manual; external confirmation was not claimed");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const downloadRentPaymentReport = async (event: React.FormEvent) => {
    event.preventDefault();
    const params = new URLSearchParams();
    if (rentReportStartDate) params.set("start_date", rentReportStartDate);
    if (rentReportEndDate) params.set("end_date", rentReportEndDate);
    if (rentReportCurrency.trim()) params.set("currency", rentReportCurrency.trim().toUpperCase());
    setRentReportDownloading(true);
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/reports/rent-payments.csv${params.size ? `?${params}` : ""}`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Report download failed (${response.status}).`);
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = "rent-payment-report.csv";
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      onToast(response.headers.get("X-Report-Truncated") === "true"
        ? "Downloaded the first 5,000 matching rent payments; narrow the filters for the rest."
        : "Rent payment report downloaded.");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setRentReportDownloading(false);
    }
  };

  const downloadRentArrearsReport = async (event: React.FormEvent) => {
    event.preventDefault();
    const params = new URLSearchParams();
    if (arrearsReportAsOfDate) params.set("as_of_date", arrearsReportAsOfDate);
    if (arrearsReportCurrency.trim()) {
      params.set("currency", arrearsReportCurrency.trim().toUpperCase());
    }
    setArrearsReportDownloading(true);
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/reports/rent-arrears.csv${params.size ? `?${params}` : ""}`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Arrears report download failed (${response.status}).`);
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = "rent-arrears-report.csv";
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      onToast(response.headers.get("X-Report-Truncated") === "true"
        ? "Downloaded the first 5,000 matching arrears; narrow the filters for the rest."
        : `Rent arrears report downloaded as of ${response.headers.get("X-Report-As-Of") || "today"}.`);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setArrearsReportDownloading(false);
    }
  };

  const createPropertyExpense = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!expensePropertyId || !expenseAmount || !expenseDate) {
      onToast("Select a property and enter an amount and expense date.", true);
      return;
    }
    setExpenseSaving(true);
    try {
      await api("/api/real-estate/expenses", {
        method: "POST",
        body: {
          property_id: expensePropertyId,
          category: expenseCategory,
          amount: expenseAmount,
          currency: expenseCurrency.trim().toUpperCase(),
          expense_date: expenseDate,
          reference: expenseReference.trim(),
          notes: expenseNotes.trim(),
        },
      });
      setExpenseAmount("");
      setExpenseReference("");
      setExpenseNotes("");
      onToast("Owner-entered expense recorded; it is not independently verified.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setExpenseSaving(false);
    }
  };

  const downloadLandlordReport = async (
    report: "expenses" | "portfolio" | "maintenance",
  ) => {
    const params = new URLSearchParams();
    if (rentReportStartDate) params.set("start_date", rentReportStartDate);
    if (rentReportEndDate) params.set("end_date", rentReportEndDate);
    if (report === "expenses" && rentReportCurrency.trim()) {
      params.set("currency", rentReportCurrency.trim().toUpperCase());
    }
    const endpoint = {
      expenses: "expenses.csv",
      portfolio: "portfolio.csv",
      maintenance: "maintenance.csv",
    }[report];
    setLandlordReportDownloading(report);
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/reports/${endpoint}${params.size ? `?${params}` : ""}`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Report download failed (${response.status}).`);
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = {
        expenses: "property-expenses.csv",
        portfolio: "landlord-portfolio.csv",
        maintenance: "maintenance-work-orders.csv",
      }[report];
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      const notice = response.headers.get("X-Report-Notice");
      onToast(
        `${report === "portfolio" ? "Portfolio" : report === "maintenance" ? "Maintenance" : "Expense"} report downloaded.${notice ? ` ${notice}` : ""}`,
      );
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setLandlordReportDownloading(null);
    }
  };

  const createMaintenanceRequest = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!maintenancePropertyId || !maintenanceTitle.trim() || !maintenanceDescription.trim()) {
      onToast("Select a property and enter a title and description.", true);
      return;
    }
    try {
      await api("/api/real-estate/maintenance", {
        method: "POST",
        body: {
          property_id: maintenancePropertyId,
          lease_id: maintenanceLeaseId || null,
          title: maintenanceTitle.trim(),
          description: maintenanceDescription.trim(),
          category: maintenanceCategory,
          urgency: maintenanceUrgency,
          attachment_document_ids: maintenanceAttachmentDocumentIds,
        },
      });
      setMaintenancePropertyId("");
      setMaintenanceLeaseId("");
      setMaintenanceTitle("");
      setMaintenanceDescription("");
      setMaintenanceCategory("general");
      setMaintenanceUrgency("normal");
      setMaintenanceAttachmentDocumentIds([]);
      onToast("Maintenance request submitted");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const submitTenantMaintenanceRequest = async (event: React.FormEvent) => {
    event.preventDefault();
    const lease = tenantPortalLeases.find((item) => item.id === tenantMaintenanceLeaseId);
    if (!lease || !tenantMaintenanceTitle.trim() || !tenantMaintenanceDescription.trim()) {
      onToast("Select a linked lease and enter an issue title and description.", true);
      return;
    }
    setTenantMaintenanceSubmitting(true);
    try {
      const attachmentDocumentIds: string[] = [];
      for (const file of tenantMaintenanceFiles) {
        const form = new FormData();
        form.append("file", file);
        const response = await authenticatedFetch("/api/documents", {
          method: "POST",
          body: form,
        });
        if (!response.ok) {
          const detail = await response.json().catch(() => null) as { error?: { message?: string }; detail?: string } | null;
          throw new Error(detail?.error?.message || detail?.detail || `Evidence upload failed (${response.status}).`);
        }
        const uploaded = await response.json() as { id: string; status: string };
        if (uploaded.status !== "ready") {
          throw new Error(`Evidence "${file.name}" is not ready yet. Wait for document processing and submit the request again.`);
        }
        attachmentDocumentIds.push(uploaded.id);
      }
      await api("/api/real-estate/maintenance", {
        method: "POST",
        body: {
          property_id: lease.property.id,
          lease_id: lease.id,
          title: tenantMaintenanceTitle.trim(),
          description: tenantMaintenanceDescription.trim(),
          category: tenantMaintenanceCategory,
          urgency: tenantMaintenanceUrgency,
          attachment_document_ids: attachmentDocumentIds,
        },
      });
      setTenantMaintenanceTitle("");
      setTenantMaintenanceDescription("");
      setTenantMaintenanceCategory("general");
      setTenantMaintenanceUrgency("normal");
      setTenantMaintenanceFiles([]);
      onToast("Maintenance request submitted to your property manager.");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setTenantMaintenanceSubmitting(false);
    }
  };

  const downloadMaintenanceEvidence = async (
    maintenanceId: string,
    attachment: MaintenanceRequest["attachments"][number],
  ) => {
    try {
      const response = await authenticatedFetch(
        `/api/real-estate/maintenance/${maintenanceId}/evidence/${attachment.id}`,
      );
      if (!response.ok) {
        const detail = await response.json().catch(() => null) as { error?: { message?: string } } | null;
        throw new Error(detail?.error?.message || `Evidence download failed (${response.status}).`);
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = attachment.filename;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const submitListingReport = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedProperty || listingReportDescription.trim().length < 10) {
      onToast("Describe the concern (at least 10 characters).", true);
      return;
    }
    try {
      await api(`/api/real-estate/listings/${selectedProperty.id}/reports`, {
        method: "POST",
        body: {
          category: listingReportCategory,
          description: listingReportDescription.trim(),
        },
      });
      setListingReportDescription("");
      onToast("Listing concern submitted for moderator review");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const geocodePropertyLocation = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!geocodeLocation.trim()) {
      onToast("Enter a location to locate.", true);
      return;
    }
    try {
      const result = await api<{ location: { lat: number; lon: number; display_name: string; provider: string } }>(
        "/api/real-estate/location/geocode",
        { method: "POST", body: { location: geocodeLocation.trim() } },
      );
      setMapCenter({ lat: result.location.lat, lon: result.location.lon });
      setCity(result.location.display_name);
      onToast(`Located by ${result.location.provider}`);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const findNearbyPlaces = async () => {
    if (!mapCenter && !geocodeLocation.trim()) {
      onToast("Locate a property or enter a location first.", true);
      return;
    }
    const location = mapCenter ? `${mapCenter.lat},${mapCenter.lon}` : geocodeLocation;
    try {
      const result = await api<{ nearby: { provider: string; results: Array<{ name: string; distance_km: number }> } }>(
        "/api/real-estate/location/nearby",
        { method: "POST", body: { location, query: nearbyQuery, radius_km: 5 } },
      );
      onToast(`Found ${result.nearby.results.length} nearby place(s) via ${result.nearby.provider}`);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const searchPublicProperties = async (rawQuery: string) => {
    const query = rawQuery.trim();
    if (query.length < 3) {
      setOnlinePropertyError("Enter at least 3 characters describing the property.");
      setOnlinePropertyResults([]);
      return;
    }
    setOnlinePropertyLoading(true);
    setOnlinePropertyQuery(query);
    setOnlinePropertyError("");
    setOnlinePropertyResults([]);
    try {
      const params = new URLSearchParams({ query });
      const result = await api<{
        results: PublicPropertySearchResult[];
        disclaimer: string;
      }>(`/api/real-estate/discover/web-search?${params}`);
      setOnlinePropertyResults(result.results || []);
      setOnlinePropertyDisclaimer(result.disclaimer || "");
      onToast(`Found ${result.results.length} public web result(s). Verify details with each source.`);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setOnlinePropertyError(message);
      onToast(message, true);
    } finally {
      setOnlinePropertyLoading(false);
    }
  };

  const submitPropertySearch = () => {
    if (propertySearchSource === "online") {
      const query = naturalLanguageSearch.trim() || [
        searchText.trim(),
        city.trim(),
        listingType && `${listingType} property`,
        propertyType && `${propertyType} property`,
        bedrooms && `${bedrooms} bedrooms`,
        minPrice && `minimum price ${minPrice}`,
        maxPrice && `maximum price ${maxPrice}`,
      ].filter(Boolean).join(" ");
      void searchPublicProperties(query);
      return;
    }
    setListingOffset(0);
    void load(0);
  };

  const interpretNaturalLanguageSearch = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!naturalLanguageSearch.trim()) {
      onToast("Enter a property search.", true);
      return;
    }
    if (propertySearchSource === "online") {
      await searchPublicProperties(naturalLanguageSearch);
      return;
    }
    try {
      const result = await api<{
        filters: Record<string, unknown>;
        unresolved_requirements: string[];
      }>("/api/real-estate/search/interpret", {
        method: "POST",
        body: { message: naturalLanguageSearch.trim() },
      });
      const filters = result.filters;
      if (typeof filters.city === "string") setCity(filters.city);
      if (typeof filters.listing_type === "string") setListingType(filters.listing_type as "" | "sale" | "rent" | "lease" | "short_stay" | "commercial_lease");
      if (typeof filters.property_type === "string") setPropertyType(filters.property_type as "" | "residential" | "commercial" | "industrial" | "agricultural" | "land" | "hospitality" | "mixed_use" | "development" | "other");
      if (typeof filters.max_price === "number") setMaxPrice(String(filters.max_price));
      if (typeof filters.bedrooms === "number") setBedrooms(String(filters.bedrooms));
      setListingOffset(0);
      onToast(
        result.unresolved_requirements.length
          ? `Search parsed; clarification needed: ${result.unresolved_requirements.join(" ")}`
          : "Search requirements parsed",
        result.unresolved_requirements.length > 0,
      );
      window.setTimeout(() => void load(0), 0);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const saveAgentProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    loadVersion.current += 1;
    try {
      const result = await api<{ profile: AgentProfile }>("/api/real-estate/agents/me/profile", {
        method: "PUT",
        body: {
          organization_id: capabilities?.organization_id || null,
          license_number: agentLicense.trim(),
          bio: agentBio.trim(),
          specializations: agentSpecializations
            .split(",")
            .map((value) => value.trim())
            .filter(Boolean),
        },
      });
      setAgentProfile(result.profile);
      onToast("Agent profile saved");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const askRealEstateAI = async (event: React.FormEvent) => {
    event.preventDefault();
    if (aiQuestion.trim().length < 3) {
      onToast("Enter a Real Estate question.", true);
      return;
    }
    try {
      const result = await api<{
        answer: string;
        data_sources: string[];
        disclaimer: string;
      }>("/api/real-estate/ai/query", {
        method: "POST",
        body: { message: aiQuestion.trim() },
      });
      setAiAnswer(`${result.answer}\n\n${result.disclaimer}`);
      setAiSources(result.data_sources || []);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const uploadPropertyDocument = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!propertyDocumentFile) {
      onToast("Choose a private property document.", true);
      return;
    }
    try {
      const form = new FormData();
      form.append("file", propertyDocumentFile);
      const uploadResponse = await authenticatedFetch("/api/documents", {
        method: "POST",
        body: form,
      });
      if (!uploadResponse.ok) {
        const detail = await uploadResponse.json().catch(() => null) as { error?: { message?: string }; detail?: string } | null;
        throw new Error(detail?.error?.message || detail?.detail || "Private document upload failed.");
      }
      const uploaded = await uploadResponse.json() as { id: string };
      await api("/api/real-estate/documents", {
        method: "POST",
        body: {
          document_id: uploaded.id,
          category: propertyDocumentCategory,
          listing_id: propertyDocumentListingId || null,
        },
      });
      setPropertyDocumentFile(null);
      setPropertyDocumentListingId("");
      onToast("Property document uploaded and linked");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createPropertyConversation = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!conversationParticipantId.trim()) {
      onToast("Enter the participant user ID.", true);
      return;
    }
    try {
      const result = await api<{ conversation: PropertyConversation }>("/api/real-estate/conversations", {
        method: "POST",
        body: {
          participant_user_id: conversationParticipantId.trim(),
          subject: conversationSubject.trim(),
        },
      });
      setConversationParticipantId("");
      setConversationSubject("");
      setSelectedConversationId(result.conversation.id);
      onToast("Property conversation created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const openPropertyConversation = async (conversationId: string) => {
    setSelectedConversationId(conversationId);
    try {
      const result = await api<{ messages: PropertyMessage[] }>(
        `/api/real-estate/conversations/${conversationId}/messages`,
      );
      setPropertyMessages(result.messages || []);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createDevelopmentUnit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedDevelopmentId || !unitReference.trim()) {
      onToast("Select a development and enter a unit reference.", true);
      return;
    }
    try {
      await api(`/api/real-estate/discover/developments/${selectedDevelopmentId}/units`, {
        method: "POST",
        body: {
          unit_reference: unitReference.trim(),
          unit_type: unitType,
          bedrooms: unitBedrooms ? Number(unitBedrooms) : null,
          price: unitPrice ? Number(unitPrice) : null,
          currency: developmentCurrency,
          availability_status: "available",
        },
      });
      setUnitReference("");
      setUnitBedrooms("");
      setUnitPrice("");
      onToast("Development unit created.");
      const units = await api<{ units: Array<Record<string, unknown>> }>(
        `/api/real-estate/discover/developments/${selectedDevelopmentId}/units`,
      );
      setDevelopmentUnits(units.units || []);
      await load(0, "developments");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const createDevelopment = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!developmentName.trim()) {
      onToast("Enter a development name.", true);
      return;
    }
    try {
      await api<{ development: Record<string, unknown> }>("/api/real-estate/discover/developments", {
        method: "POST",
        body: {
          name: developmentName.trim(),
          description: developmentDescription.trim(),
          country: developmentCountry.toUpperCase(),
          city: developmentCity.trim(),
          currency: developmentCurrency.toUpperCase(),
          status: "planned",
        },
      });
      setDevelopmentName("");
      setDevelopmentCity("");
      setDevelopmentDescription("");
      onToast("Development created.");
      await load(0, "developments");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const sendPropertyMessage = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedConversationId || !messageText.trim()) {
      onToast("Select a conversation and enter a message.", true);
      return;
    }
    try {
      await api(`/api/real-estate/conversations/${selectedConversationId}/messages`, {
        method: "POST",
        body: { content: messageText.trim(), attachment_document_ids: [] },
      });
      setMessageText("");
      await openPropertyConversation(selectedConversationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const calculateMortgage = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!mortgagePrincipal || !mortgageRate || !mortgageYears) {
      onToast("Enter principal, annual rate and term.", true);
      return;
    }
    try {
      const result = await api<{ estimate: Record<string, unknown> }>("/api/real-estate/calculators/mortgage", {
        method: "POST",
        body: {
          principal: Number(mortgagePrincipal),
          annual_interest_rate: Number(mortgageRate),
          years: Number(mortgageYears),
        },
      });
      setMortgageResult(result.estimate);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const calculateYield = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!yieldPrice || !yieldRent) {
      onToast("Enter purchase price and annual rent.", true);
      return;
    }
    try {
      const result = await api<{ estimate: Record<string, unknown> }>("/api/real-estate/calculators/yield", {
        method: "POST",
        body: {
          purchase_price: Number(yieldPrice),
          annual_rent: Number(yieldRent),
          annual_expenses: yieldExpenses ? Number(yieldExpenses) : 0,
        },
      });
      setYieldResult(result.estimate);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div>
        <h2 style={{ margin: 0 }}>{t("realEstateTitle")}</h2>
        <p style={{ color: "var(--text-dim)", marginTop: 6 }}>
          {t("realEstateDescription")}
        </p>
        {workspaces && workspaces.roles.length > 0 && (
          <label style={{ display: "inline-flex", alignItems: "center", gap: 8, marginTop: 8 }}>
            <span style={{ color: "var(--text-dim)", fontSize: 12 }}>Workspace</span>
            <select
              aria-label="Real Estate workspace"
              value={workspaces.preferred_role}
              onChange={(event) => void switchRealEstateWorkspace(event.target.value)}
            >
              {Object.entries(WORKSPACE_LABELS).map(([role, label]) => (
                <option key={role} value={role}>
                  {workspaces.roles.includes(role) ? label : `Add workspace: ${label}`}
                </option>
              ))}
            </select>
          </label>
        )}
        <p style={{ color: "var(--text-dim)", fontSize: 12 }}>
          Valuations and verification are not performed automatically. Confirm local sources and regulations before publication.
        </p>
      </div>

      {workspaces && !workspaces.onboarding_complete && (
        <section aria-label="Real Estate onboarding" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "grid", gap: 10 }}>
          <h3 style={{ margin: 0 }}>Choose your Real Estate role</h3>
          <p style={{ color: "var(--text-dim)", margin: 0, fontSize: 13 }}>
            You are signed in to Jalora. Choose the workspace that matches you; each role gets its own dashboard and relevant tools. You can add or switch workspaces later.
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {[
              ["consumer", "Explore properties"],
              ["tenant", "View a rental lease"],
              ["owner", "Manage properties I own"],
              ["landlord", "Manage rentals"],
              ["property_manager", "Manage properties for others"],
              ["agent", "Work as an agent"],
              ["agency", "Manage an agency"],
              ["developer", "Manage developments"],
              ["investor", "Track property investments"],
            ].map(([role, label]) => (
              <label key={role} className="btn" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <input
                  type="checkbox"
                  checked={onboardingRoles.includes(role)}
                  onChange={(event) => {
                    if (event.target.checked) {
                      setOnboardingRoles((current) => [...current, role]);
                      setOnboardingPreferredRole(role);
                      return;
                    }
                    const nextRoles = onboardingRoles.filter((item) => item !== role);
                    setOnboardingRoles(nextRoles);
                    if (onboardingPreferredRole === role) {
                      setOnboardingPreferredRole(nextRoles[0] || "consumer");
                    }
                  }}
                />
                {label}
              </label>
            ))}
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" className="btn primary" onClick={() => void saveRealEstateOnboarding()}>Continue to my dashboard</button>
            <button type="button" className="btn" onClick={() => {
              setOnboardingRoles(["consumer"]);
              void saveRealEstateOnboarding(["consumer"]);
            }}>Skip and explore</button>
          </div>
        </section>
      )}

      {workspaces && capabilities && (
        <section aria-label="Real Estate role workspaces" style={{ display: "grid", gap: 10 }}>
          <div>
            <h3 style={{ margin: 0 }}>Choose your Real Estate space</h3>
            <p style={{ color: "var(--text-dim)", margin: "5px 0 0", fontSize: 13 }}>
              Pick a role to switch to its focused dashboard. Add multiple workspaces in onboarding if you use Jalora in more than one capacity.
            </p>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))", gap: 10 }}>
            {REAL_ESTATE_WORKSPACE_CARDS.map((card) => {
              const isCurrent = workspaces.active_role === card.role;
              return (
                <article key={card.role} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
                  <h4 style={{ margin: 0 }}>{card.title}</h4>
                  <p style={{ color: "var(--text-dim)", fontSize: 13, margin: 0, flex: 1 }}>{card.description}</p>
                  <button
                    type="button"
                    className={isCurrent ? "btn primary" : "btn"}
                    aria-current={isCurrent ? "page" : undefined}
                    onClick={() => void openPersonaWorkspace(card.role, card.section)}
                  >
                    {isCurrent ? "Open current space" : card.action}
                  </button>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {capabilities && (
        <nav aria-label="Real Estate workspace" style={{ display: "flex", flexWrap: "wrap", gap: 8, borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
          {capabilities.sections.map((id) => (
            <button
              key={id}
              type="button"
              aria-current={section === id ? "page" : undefined}
              className={section === id ? "btn primary" : "btn"}
              onClick={() => selectSection(id)}
            >
              {SECTION_LABELS[id] || id}
            </button>
          ))}
        </nav>
      )}

      {section === "overview" && (
        <section aria-label="Real Estate overview">
          <h3 style={{ marginTop: 0 }}>
            Your {workspaceRoleLabels[activeWorkspaceRole] || activeWorkspaceRole.replace(/_/g, " ")} workspace
          </h3>
          <div aria-label="Workspace metrics" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 10 }}>
            {overviewCards.map((card) => (
              <div key={card.label} style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 14 }}>
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{card.label}</div>
                <strong style={{ display: "block", fontSize: 22 }}>{loading ? "—" : card.value}</strong>
                {capabilities?.sections.includes(card.section) && (
                  <button
                    type="button"
                    className="btn"
                    aria-label={`Open ${SECTION_LABELS[card.section] || card.section}: ${card.label}`}
                    onClick={() => selectSection(card.section)}
                    style={{ marginTop: 8 }}
                  >
                    Open {SECTION_LABELS[card.section] || card.section}
                  </button>
                )}
              </div>
            ))}
          </div>
          {capabilities && (
            <p style={{ color: "var(--text-dim)", fontSize: 13 }}>
              Access level: {capabilities.role}{capabilities.organization_id ? " · organization workspace" : " · personal workspace"}.
            </p>
          )}
          {recentlyViewed.length > 0 && (
            <div style={{ marginTop: 16 }}>
              <h3>Recently viewed</h3>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 10 }}>
                {recentlyViewed.slice(0, 6).map((item) => (
                  <button
                    key={item.listing.id}
                    type="button"
                    className="btn"
                    onClick={() => void openProperty(item.listing.id)}
                    style={{ textAlign: "left", minHeight: 72 }}
                  >
                    <strong>{item.listing.title}</strong>
                    <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 4 }}>
                      {[item.listing.city, item.listing.locality].filter(Boolean).join(", ") || "Location not provided"}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {section === "discover" && (
        <section aria-label="Discover properties" style={{ display: "grid", gap: 12 }}>
          <fieldset style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 12 }}>
            <legend>Where should Jalora search?</legend>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                <input
                  type="radio"
                  name="property-search-source"
                  value="jalora"
                  checked={propertySearchSource === "jalora"}
                  onChange={() => {
                    setPropertySearchSource("jalora");
                    setOnlinePropertyResults([]);
                    setOnlinePropertyError("");
                  }}
                />
                Jalora marketplace
              </label>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                <input
                  type="radio"
                  name="property-search-source"
                  value="online"
                  checked={propertySearchSource === "online"}
                  onChange={() => {
                    setPropertySearchSource("online");
                    setOnlinePropertyResults([]);
                    setOnlinePropertyError("");
                  }}
                />
                Search properties across the public web
              </label>
            </div>
          </fieldset>
          <aside aria-label="Property listing sources" style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 12 }}>
            <strong>
              {propertySearchSource === "jalora"
                ? "Jalora property listings"
                : "Public web property search"}
            </strong>
            <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "5px 0 0" }}>
              {propertySearchSource === "jalora"
                ? "Search active listings submitted to Jalora and authorized property-source feeds. Listings are not independently verified unless their verification status says so. Confirm availability, ownership, price, and legal details directly."
                : "Search public web pages for property listings matching your description. Results link to their original websites; they are not Jalora listings, are not endorsements, and may be outdated. Confirm all details with the source."}
            </p>
            {propertySearchSource === "jalora" && (
              <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 8 }}>
                Africa-ready country configuration: {discoverCountries.length} countries loaded · Authorized source connectors: {discoverSources.length}
              </div>
            )}
          </aside>
          <form onSubmit={interpretNaturalLanguageSearch} style={{ display: "flex", gap: 8 }}>
            <input
              aria-label="Natural language property search"
              placeholder="Find a two-bedroom apartment in Nairobi below KSh 50,000 per month"
              value={naturalLanguageSearch}
              onChange={(event) => setNaturalLanguageSearch(event.target.value)}
              style={{ flex: 1 }}
              maxLength={2000}
            />
            <button className="btn primary" type="submit" disabled={onlinePropertyLoading}>
              {propertySearchSource === "online" ? "Search online" : "Search naturally"}
            </button>
          </form>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input aria-label="Search property name or description" placeholder="Title, description or location" value={searchText} onChange={(event) => setSearchText(event.target.value)} />
            <input aria-label="Minimum land area" placeholder="Min land m²" type="number" min="0" value={minLandArea} onChange={(event) => setMinLandArea(event.target.value)} />
            <input aria-label="Minimum bathrooms" placeholder="Bathrooms" type="number" min="0" value={bathrooms} onChange={(event) => setBathrooms(event.target.value)} />
            <input aria-label="Amenities" placeholder="Amenities (comma separated)" value={amenities} onChange={(event) => setAmenities(event.target.value)} />
            <input aria-label="Currency" placeholder="Currency (KES, USD)" value={currencyFilter} onChange={(event) => setCurrencyFilter(event.target.value)} maxLength={3} />
            <input aria-label="Agent ID" placeholder="Assigned agent ID" value={agentFilter} onChange={(event) => setAgentFilter(event.target.value)} />
            <input aria-label="Agency ID" placeholder="Agency ID" value={agencyFilter} onChange={(event) => setAgencyFilter(event.target.value)} />
            <input aria-label="Listed after" type="datetime-local" value={listedAfter} onChange={(event) => setListedAfter(event.target.value)} />
            <select aria-label="Property view mode" value={viewMode} onChange={(event) => setViewMode(event.target.value as "grid" | "list")}>
              <option value="grid">Grid view</option>
              <option value="list">List view</option>
            </select>
          </div>
          <form onSubmit={geocodePropertyLocation} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              aria-label="Location to geocode"
              placeholder="Location (for example Nairobi)"
              value={geocodeLocation}
              onChange={(event) => setGeocodeLocation(event.target.value)}
              style={{ flex: 1, minWidth: 220 }}
            />
            <input
              aria-label="Nearby facility"
              placeholder="Nearby (school, hospital, road)"
              value={nearbyQuery}
              onChange={(event) => setNearbyQuery(event.target.value)}
            />
            <button className="btn" type="submit">Locate</button>
            <button className="btn" type="button" onClick={() => void findNearbyPlaces()}>Find nearby</button>
          </form>
          {(mapCenter || mapMarkers.length > 0) && (
            <div style={{ border: "1px solid var(--border)", borderRadius: 12, overflow: "hidden", height: 320 }}>
              <iframe
                title="Property location map"
                src={`https://www.openstreetmap.org/export/embed.html?bbox=${
                  ((mapCenter?.lon ?? Number(mapMarkers[0]?.longitude ?? 36.817)) - 0.08)
                },${((mapCenter?.lat ?? Number(mapMarkers[0]?.latitude ?? -1.286)) - 0.05)},${
                  ((mapCenter?.lon ?? Number(mapMarkers[0]?.longitude ?? 36.817)) + 0.08)
                },${((mapCenter?.lat ?? Number(mapMarkers[0]?.latitude ?? -1.286)) + 0.05)}&layer=mapnik`}
                style={{ width: "100%", height: "100%", border: 0 }}
                loading="lazy"
              />
            </div>
          )}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input aria-label="Filter by city" placeholder="City" value={city} onChange={(event) => setCity(event.target.value)} />
            <select value={listingType} onChange={(event) => setListingType(event.target.value as "" | "sale" | "rent" | "lease" | "short_stay" | "commercial_lease")}>
              <option value="">Any listing type</option>
              <option value="sale">Sale</option>
              <option value="rent">Rent</option>
              <option value="lease">Lease</option>
              <option value="short_stay">Short stay</option>
              <option value="commercial_lease">Commercial lease</option>
            </select>
            <select aria-label="Property category" value={propertyType} onChange={(event) => setPropertyType(event.target.value as "" | "residential" | "commercial" | "industrial" | "agricultural" | "land" | "hospitality" | "mixed_use" | "development" | "other")}>
              <option value="">Any category</option>
              <option value="residential">Residential</option>
              <option value="commercial">Commercial</option>
              <option value="industrial">Industrial</option>
              <option value="agricultural">Agricultural land</option>
              <option value="land">Land</option>
              <option value="hospitality">Hotels & hospitality</option>
              <option value="mixed_use">Mixed use</option>
              <option value="development">Development / off-plan</option>
              <option value="other">Other</option>
            </select>
            <input aria-label="Minimum price" placeholder="Min price" type="number" min="0" step="any" value={minPrice} onChange={(event) => setMinPrice(event.target.value)} />
            <input aria-label="Maximum price" placeholder="Max price" type="number" min="0" step="any" value={maxPrice} onChange={(event) => setMaxPrice(event.target.value)} />
            <input aria-label="Minimum bedrooms" placeholder="Bedrooms" type="number" min="0" step="1" value={bedrooms} onChange={(event) => setBedrooms(event.target.value)} />
            <select aria-label="Sort properties" value={sortOrder} onChange={(event) => setSortOrder(event.target.value as "recent" | "price_asc" | "price_desc")}>
              <option value="recent">Most recent</option>
              <option value="price_asc">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
            </select>
            <button
              className="btn"
              type="button"
              onClick={submitPropertySearch}
              disabled={onlinePropertyLoading}
            >
              {onlinePropertyLoading
                ? "Searching..."
                : propertySearchSource === "online" ? "Search online" : "Search Jalora"}
            </button>
            {propertySearchSource === "jalora" && capabilities?.capabilities.can_manage_listings && (
              <button className="btn" onClick={() => void saveSearch()}>Save Search</button>
            )}
          </div>
          {propertySearchSource === "jalora" ? (
            <>
              {renderListings(listings, "No listings match the current filters.", false, true, true)}
              {externalResults.length > 0 && (
                <div aria-label="Authorized external property results" style={{ display: "grid", gap: 8 }}>
                  <h3 style={{ margin: "4px 0" }}>Authorized source results</h3>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 10 }}>
                    {externalResults.map((result) => {
                      const listing = (result.listing || {}) as Record<string, unknown>;
                      const source = (result.source || {}) as Record<string, unknown>;
                      const jaloraRoute = source.jalora_transaction_authorized === true
                        && source.contact_routing === "jalora";
                      return (
                        <article key={String(result.record_id)} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                          <strong>{String(listing.title || "Source listing")}</strong>
                          <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 5 }}>
                            {[listing.city, listing.country].filter(Boolean).join(", ") || "Location not provided"}
                          </div>
                          <div style={{ fontSize: 13, marginTop: 8 }}>
                            {listing.currency ? `${String(listing.currency)} ` : ""}{listing.price == null ? "Price not provided" : Number(listing.price).toLocaleString()}
                          </div>
                          <div style={{ fontSize: 12, marginTop: 8 }}>Source: {String(source.name || "Unknown source")}</div>
                          <div style={{ fontSize: 12, marginTop: 4 }}>
                            Availability: {String(result.availability_status)} · {String(result.freshness_status)}
                          </div>
                          {jaloraRoute ? (
                            <form
                              onSubmit={(event) => void submitExternalPropertyEnquiry(event, String(result.record_id))}
                              style={{ display: "grid", gap: 6, marginTop: 10 }}
                            >
                              <strong style={{ fontSize: 13 }}>Enquire through Jalora</strong>
                              <input name="name" aria-label="Your name" placeholder="Your name" required maxLength={255} />
                              <input name="email" aria-label="Email" placeholder="Email" type="email" maxLength={255} />
                              <input name="phone" aria-label="Phone" placeholder="Phone" maxLength={64} />
                              <textarea name="message" aria-label="Message" placeholder="Message to the provider" maxLength={5000} rows={2} />
                              <button className="btn primary" type="submit">Send enquiry</button>
                              <span style={{ color: "var(--text-dim)", fontSize: 11 }}>
                                Saved to the provider's Jalora workspace; external delivery is not confirmed.
                              </span>
                            </form>
                          ) : typeof result.external_url === "string" && result.external_url ? (
                            <a className="btn" href={result.external_url} target="_blank" rel="noopener noreferrer" style={{ marginTop: 10, display: "inline-block" }}>
                              Open provider-approved listing
                            </a>
                          ) : (
                            <p style={{ color: "var(--text-dim)", fontSize: 12 }}>
                              The provider has not supplied an approved external contact link.
                            </p>
                          )}
                        </article>
                      );
                    })}
                  </div>
                </div>
              )}
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span aria-live="polite">
                  {listingTotal} matching properties · {listings.length
                    ? `Showing ${listingOffset + 1}–${Math.min(listingOffset + listings.length, listingTotal)}`
                    : "No properties on this page"}
                </span>
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn" disabled={listingOffset === 0 || loading} onClick={() => {
                    const nextOffset = Math.max(0, listingOffset - 20);
                    setListingOffset(nextOffset);
                    void load(nextOffset);
                  }}>Previous</button>
                  <button className="btn" disabled={listingOffset + listings.length >= listingTotal || loading} onClick={() => {
                    const nextOffset = listingOffset + 20;
                    setListingOffset(nextOffset);
                    void load(nextOffset);
                  }}>Next</button>
                </div>
              </div>
            </>
          ) : (
            <section aria-label="Public web property search results" style={{ display: "grid", gap: 10 }}>
              <h3 style={{ margin: 0 }}>Online property results</h3>
              {onlinePropertyLoading && <p role="status">Searching public property pages...</p>}
              {onlinePropertyError && <p role="alert">{onlinePropertyError}</p>}
              {!onlinePropertyLoading && !onlinePropertyError && onlinePropertyResults.length === 0 && (
                <p style={{ color: "var(--text-dim)" }}>
                  Describe a property above and choose Search online to see matching public pages.
                </p>
              )}
              {onlinePropertyResults.length > 0 && (
                <>
                  <p aria-live="polite" style={{ color: "var(--text-dim)", margin: 0 }}>
                    {onlinePropertyResults.length} public web result(s) for “{onlinePropertyQuery}”
                  </p>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 10 }}>
                    {onlinePropertyResults.map((result) => (
                      <article key={result.url} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "flex", flexDirection: "column", gap: 8 }}>
                        <h4 style={{ margin: 0 }}>{result.title}</h4>
                        <span style={{ color: "var(--text-dim)", fontSize: 12 }}>{result.domain}</span>
                        <p style={{ fontSize: 13, margin: 0, flex: 1 }}>
                          {result.description || "Open the source page for listing details."}
                        </p>
                        <a
                          className="btn primary"
                          href={result.url}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          View property on {result.domain}
                        </a>
                      </article>
                    ))}
                  </div>
                  {onlinePropertyDisclaimer && (
                    <p style={{ color: "var(--text-dim)", fontSize: 12, margin: 0 }}>
                      {onlinePropertyDisclaimer}
                    </p>
                  )}
                </>
              )}
            </section>
          )}
        </section>
      )}

      {section === "saved-properties" && (
        <section aria-label="Saved properties" style={{ display: "grid", gap: 12 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
            <h3 style={{ margin: 0 }}>Saved properties</h3>
            <button className="btn primary" disabled={compareIds.length < 2} onClick={() => void compareSavedProperties()}>
              Compare selected ({compareIds.length}/5)
            </button>
          </div>
          {savedProperties.length === 0 && <p style={{ color: "var(--text-dim)" }}>No saved properties yet. Save a listing from Discover Properties.</p>}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 12 }}>
            {savedProperties.map((saved) => (
              <article key={saved.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                <h4 style={{ margin: "0 0 6px" }}>{saved.listing.title}</h4>
                <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
                  {[saved.listing.city, saved.listing.locality].filter(Boolean).join(", ") || "Location not provided"}
                </div>
                <div style={{ margin: "8px 0" }}>
                  {saved.listing.currency} {saved.listing.price == null ? "Price not provided" : saved.listing.price.toLocaleString()}
                </div>
                <label style={{ display: "grid", gap: 4, marginTop: 8 }}>
                  <span>Collection</span>
                  <input value={saved.collection} maxLength={100} onChange={(event) => updateSavedPropertyLocally(saved.listing_id, "collection", event.target.value)} />
                </label>
                <label style={{ display: "grid", gap: 4, marginTop: 8 }}>
                  <span>Private note</span>
                  <textarea value={saved.note} maxLength={5000} rows={2} onChange={(event) => updateSavedPropertyLocally(saved.listing_id, "note", event.target.value)} />
                </label>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                  <button className="btn" onClick={() => void persistSavedProperty(saved)}>Save changes</button>
                  <button className="btn" disabled={savingPropertyId === saved.listing_id} onClick={() => void saveProperty(saved.listing_id)}>Remove</button>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <input
                      type="checkbox"
                      aria-label={`Compare ${saved.listing.title}`}
                      checked={compareIds.includes(saved.listing_id)}
                      onChange={(event) => {
                        const checked = event.currentTarget.checked;
                        if (checked && compareIds.length >= 5) {
                          onToast("Compare up to five properties at a time.", true);
                          return;
                        }
                        setCompareIds((current) => checked
                          ? [...current, saved.listing_id]
                          : current.filter((id) => id !== saved.listing_id));
                        setComparison([]);
                      }}
                    />
                    Compare
                  </label>
                </div>
              </article>
            ))}
          </div>
          {comparison.length > 0 && (
            <div style={{ overflowX: "auto" }}>
              <h3>Property comparison</h3>
              <table style={{ width: "100%", borderCollapse: "collapse", minWidth: 480 }}>
                <thead>
                  <tr>
                    <th scope="col" style={{ textAlign: "left", padding: 8 }}>Details</th>
                    {comparison.map((item) => <th key={item.id} scope="col" style={{ textAlign: "left", padding: 8 }}>{item.title}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {comparisonRows.map((row) => (
                    <tr key={row.label}>
                      <th scope="row" style={{ textAlign: "left", padding: 8, borderTop: "1px solid var(--border)" }}>{row.label}</th>
                      {comparison.map((item) => (
                        <td key={item.id} style={{ padding: 8, borderTop: "1px solid var(--border)" }}>{row.value(item)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {section === "my-listings" && (
        <section aria-label="My listings" style={{ display: "grid", gap: 12 }}>
          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createListing} style={{ display: "grid", gridTemplateColumns: "1fr 160px 160px auto", gap: 8 }}>
              <input placeholder="Listing title" value={title} onChange={(event) => setTitle(event.target.value)} />
              <input placeholder="Price (KES)" value={price} onChange={(event) => setPrice(event.target.value)} inputMode="decimal" />
              <select value={listingType} onChange={(event) => setListingType(event.target.value as "" | "sale" | "rent" | "lease" | "short_stay" | "commercial_lease")}>
                <option value="">Listing type</option>
                <option value="sale">Sale</option>
                <option value="rent">Rent</option>
                <option value="lease">Lease</option>
                <option value="short_stay">Short stay</option>
                <option value="commercial_lease">Commercial lease</option>
              </select>
              <input aria-label="Bedrooms" placeholder="Bedrooms" type="number" min="0" value={bedrooms} onChange={(event) => setBedrooms(event.target.value)} />
              <input aria-label="Bathrooms" placeholder="Bathrooms" type="number" min="0" value={bathrooms} onChange={(event) => setBathrooms(event.target.value)} />
              <input aria-label="Floor area" placeholder="Floor area m²" type="number" min="0" value={areaSqm} onChange={(event) => setAreaSqm(event.target.value)} />
              <input aria-label="Land area" placeholder="Land area m²" type="number" min="0" value={landAreaSqm} onChange={(event) => setLandAreaSqm(event.target.value)} />
              <select aria-label="Furnishing status" value={furnishingStatus} onChange={(event) => setFurnishingStatus(event.target.value)}>
                <option value="">Furnishing: not specified</option>
                <option value="furnished">Furnished</option>
                <option value="partly_furnished">Partly furnished</option>
                <option value="unfurnished">Unfurnished</option>
              </select>
              <label style={{ gridColumn: "1 / -1", display: "flex", gap: 8, alignItems: "start", fontSize: 12 }}>
                <input
                  type="checkbox"
                  checked={jaloraTransactionAuthorized}
                  onChange={(event) => setJaloraTransactionAuthorized(event.target.checked)}
                />
                <span>I authorize Jalora to record enquiries and viewing requests for this listing. Offers are recorded by the listing owner or agency; Jalora does not process property payments.</span>
              </label>
              <input
                type="url"
                aria-label="Owner-approved external listing URL"
                placeholder="Owner-approved HTTPS listing URL (if not using Jalora)"
                value={ownerApprovedSourceUrl}
                onChange={(event) => setOwnerApprovedSourceUrl(event.target.value)}
                pattern="https://.+"
                style={{ gridColumn: "1 / -1" }}
              />
              <span style={{ gridColumn: "1 / -1", color: "var(--text-dim)", fontSize: 12 }}>
                To publish, enable Jalora handling or provide the external platform link you approve. A draft can be saved without either.
              </span>
              <button className="btn primary" type="submit" disabled={creating}>Create draft</button>
            </form>
          )}
          {!capabilities?.capabilities.can_manage_listings && (
            <p style={{ color: "var(--text-dim)" }}>Read-only access: your organization role cannot create listings.</p>
          )}
          {capabilities?.capabilities.can_moderate_listings && myListings.some((listing) => listing.status === "pending_review") && (
            <label style={{ display: "grid", gap: 6, maxWidth: 560 }}>
              <span>Review explanation (required for approval or rejection)</span>
              <textarea value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} maxLength={2000} rows={3} />
            </label>
          )}
          {renderListings(myListings, "You do not have any listings yet.", true)}
        </section>
      )}

      {section === "leads" && capabilities?.capabilities.can_view_crm && (
        <section aria-label="Leads and CRM" style={{ display: "grid", gap: 12 }}>
          {crmSummary && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 8 }}>
              <div><strong>{String(crmSummary.total_leads ?? 0)}</strong><div>Total leads</div></div>
              <div><strong>{String(crmSummary.overdue_follow_ups ?? 0)}</strong><div>Overdue follow-ups</div></div>
              <div><strong>{String(crmSummary.upcoming_viewings ?? 0)}</strong><div>Upcoming viewings</div></div>
              <div><strong>{String(crmSummary.conversion_rate_percent ?? 0)}%</strong><div>Conversion rate</div></div>
            </div>
          )}
          {capabilities.capabilities.can_manage_crm && (
            <form onSubmit={createLead} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxWidth: 560 }}>
              <h3 style={{ marginTop: 0 }}>Create Lead</h3>
              <div style={{ display: "grid", gap: 8 }}>
                <input placeholder="Lead name" value={leadName} onChange={(event) => setLeadName(event.target.value)} />
                <input placeholder="Email" value={leadEmail} onChange={(event) => setLeadEmail(event.target.value)} />
                <select value={leadListingId} onChange={(event) => setLeadListingId(event.target.value)}>
                  <option value="">No linked listing</option>
                  {listings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
                </select>
                <button className="btn primary" type="submit">Add Lead</button>
              </div>
            </form>
          )}
          <div>
            <h3>Leads</h3>
            {leads.length === 0 && <p style={{ color: "var(--text-dim)" }}>No leads found.</p>}
            {leads.map((lead) => (
              <div key={lead.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                <strong>{lead.name}</strong> · {lead.stage}
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{lead.email || lead.phone || "No contact details"}</div>
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                  Source: {lead.source || "marketplace"}
                  {lead.follow_up_at ? ` · Follow-up: ${new Date(lead.follow_up_at).toLocaleString()}` : ""}
                  {lead.assigned_agent_user_id ? ` · Assigned agent: ${lead.assigned_agent_user_id}` : ""}
                  {lead.stage === "lost" && lead.lost_reason ? ` · Lost reason: ${lead.lost_reason}` : ""}
                </div>
                {capabilities.capabilities.can_manage_crm && (
                  <div className="row gap" style={{ flexWrap: "wrap", marginTop: 6 }}>
                    <label>
                      Stage
                      <select
                        aria-label={`Stage for ${lead.name}`}
                        value={leadStageDrafts[lead.id] ?? lead.stage}
                        disabled={savingLeadStageId === lead.id}
                        onChange={(event) => setLeadStageDrafts((current) => ({
                          ...current,
                          [lead.id]: event.target.value,
                        }))}
                      >
                        {LEAD_STAGES.map((stage) => (
                          <option key={stage} value={stage}>{stage.replace(/_/g, " ")}</option>
                        ))}
                      </select>
                    </label>
                    {(leadStageDrafts[lead.id] ?? lead.stage) === "lost" && (
                      <label>
                        Lost reason
                        <input
                          aria-label={`Lost reason for ${lead.name}`}
                          value={leadLostReasonDrafts[lead.id] ?? lead.lost_reason ?? ""}
                          maxLength={255}
                          onChange={(event) => setLeadLostReasonDrafts((current) => ({
                            ...current,
                            [lead.id]: event.target.value,
                          }))}
                        />
                      </label>
                    )}
                    <button
                      type="button"
                      className="btn small"
                      disabled={
                        savingLeadStageId === lead.id
                        || (
                          (leadStageDrafts[lead.id] ?? lead.stage) === lead.stage
                          && (leadStageDrafts[lead.id] ?? lead.lost_reason ?? "")
                            === (lead.lost_reason ?? "")
                        )
                      }
                      onClick={() => void updateLeadStage(lead)}
                    >
                      {savingLeadStageId === lead.id ? "Saving stage…" : "Save stage"}
                    </button>
                  </div>
                )}
                <button
                  type="button"
                  className="btn small"
                  aria-expanded={Boolean(expandedLeadActivities[lead.id])}
                  onClick={() => {
                    const expanded = !expandedLeadActivities[lead.id];
                    setExpandedLeadActivities((current) => ({ ...current, [lead.id]: expanded }));
                    if (expanded) void loadLeadActivities(lead.id);
                  }}
                >
                  {expandedLeadActivities[lead.id] ? "Refresh follow-up history" : "View follow-up history"}
                </button>
                {expandedLeadActivities[lead.id] && (
                  <div aria-label={`Follow-up history for ${lead.name}`} style={{ display: "grid", gap: 8, marginTop: 8 }}>
                    {(leadActivities[lead.id] || []).length === 0
                      ? <p style={{ color: "var(--text-dim)", margin: 0 }}>No follow-up activity recorded.</p>
                      : (leadActivities[lead.id] || []).map((activity) => (
                        <div key={activity.id} style={{ borderLeft: "2px solid var(--border)", paddingLeft: 8 }}>
                          <strong>{activity.activity_type.replace(/_/g, " ")}</strong>
                          {activity.created_at && (
                            <span style={{ color: "var(--text-dim)", fontSize: 12 }}>
                              {" · "}{new Date(activity.created_at).toLocaleString()}
                            </span>
                          )}
                          <div>{activity.content}</div>
                        </div>
                      ))}
                  </div>
                )}
                {capabilities.capabilities.can_manage_crm && (
                  <div style={{ display: "grid", gap: 8, maxWidth: 560, marginTop: 8 }}>
                    <form
                      aria-label={`Schedule follow-up for ${lead.name}`}
                      onSubmit={(event) => void scheduleLeadFollowUp(event, lead.id)}
                      style={{ display: "flex", flexWrap: "wrap", gap: 6 }}
                    >
                      <input
                        type="datetime-local"
                        aria-label={`Next follow-up time for ${lead.name}`}
                        value={followUpDrafts[lead.id] || ""}
                        onChange={(event) => setFollowUpDrafts((current) => ({
                          ...current,
                          [lead.id]: event.target.value,
                        }))}
                      />
                      <button className="btn small" type="submit">Schedule follow-up</button>
                    </form>
                    <form
                      aria-label={`Log follow-up for ${lead.name}`}
                      onSubmit={(event) => void logLeadActivity(event, lead.id)}
                      style={{ display: "grid", gap: 6 }}
                    >
                      <p style={{ color: "var(--text-dim)", fontSize: 12, margin: 0 }}>
                        Record a follow-up that has already occurred. This does not send a message.
                      </p>
                      <select
                        aria-label={`Follow-up type for ${lead.name}`}
                        value={activityTypes[lead.id] || "note"}
                        onChange={(event) => setActivityTypes((current) => ({
                          ...current,
                          [lead.id]: event.target.value as LeadActivity["activity_type"],
                        }))}
                      >
                        <option value="note">Note</option>
                        <option value="call">Call</option>
                        <option value="email">Email</option>
                        <option value="meeting">Meeting</option>
                        <option value="task">Task</option>
                      </select>
                      <textarea
                        aria-label={`Follow-up note for ${lead.name}`}
                        value={activityDrafts[lead.id] || ""}
                        onChange={(event) => setActivityDrafts((current) => ({
                          ...current,
                          [lead.id]: event.target.value,
                        }))}
                        maxLength={10000}
                        placeholder="Record the authorized follow-up taken"
                      />
                      <button className="btn small" type="submit">Log follow-up</button>
                    </form>
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {section === "viewings" && (
        <section aria-label="Viewings and appointments" style={{ display: "grid", gap: 12 }}>
          {capabilities?.capabilities.can_manage_viewings && (
            <form onSubmit={createViewing} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxWidth: 560 }}>
              <h3 style={{ marginTop: 0 }}>Schedule Viewing</h3>
              <div style={{ display: "grid", gap: 8 }}>
                <select value={viewingListingId} onChange={(event) => {
                  setViewingListingId(event.target.value);
                  setViewingLeadId("");
                }}>
                  <option value="">Select listing</option>
                  {listings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
                </select>
                <select value={viewingLeadId} onChange={(event) => setViewingLeadId(event.target.value)}>
                  <option value="">No linked lead</option>
                  {leads
                    .filter((lead) => lead.listing_id === viewingListingId)
                    .map((lead) => <option key={lead.id} value={lead.id}>{lead.name}</option>)}
                </select>
                <input type="datetime-local" value={viewingAt} onChange={(event) => setViewingAt(event.target.value)} />
                <button className="btn primary" type="submit">Schedule</button>
              </div>
            </form>
          )}
          <div>
            <h3>Upcoming and recent viewings</h3>
            {viewings.length === 0 && <p style={{ color: "var(--text-dim)" }}>No viewings found.</p>}
            {viewings.map((viewing) => (
              <div key={viewing.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                <strong>{listings.find((listing) => listing.id === viewing.listing_id)?.title || "Property"} · {viewing.status}</strong>
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                  {viewing.scheduled_at ? new Date(viewing.scheduled_at).toLocaleString() : "Time not set"}
                </div>
                <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
                  {viewing.status === "requested" && capabilities?.capabilities.can_manage_viewings && (
                    <button className="btn" onClick={() => void updateViewingStatus(viewing.id, "confirmed")}>Confirm</button>
                  )}
                  {viewing.requested_by_user_id === capabilities?.user_id && ["requested", "confirmed"].includes(viewing.status) && (
                    <button className="btn" onClick={() => void updateViewingStatus(viewing.id, "cancelled")}>Cancel request</button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {section === "transactions" && (
        <section aria-label="Transactions">
          {capabilities?.capabilities.can_manage_transactions ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
              <form onSubmit={createOffer} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                <h3 style={{ marginTop: 0 }}>Record Offer</h3>
                <div style={{ display: "grid", gap: 8 }}>
                  <select value={offerListingId} onChange={(event) => {
                    setOfferListingId(event.target.value);
                    setOfferLeadId("");
                  }}>
                    <option value="">Select listing</option>
                    {listings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
                  </select>
                  <select
                    aria-label="Offer enquiry"
                    value={offerLeadId}
                    onChange={(event) => setOfferLeadId(event.target.value)}
                  >
                    <option value="">No linked enquiry</option>
                    {leads
                      .filter((lead) => lead.listing_id === offerListingId)
                      .map((lead) => <option key={lead.id} value={lead.id}>{lead.name}</option>)}
                  </select>
                  <input placeholder="Buyer name" value={offerBuyer} onChange={(event) => setOfferBuyer(event.target.value)} />
                  <input placeholder="Offer amount (KES)" value={offerAmount} onChange={(event) => setOfferAmount(event.target.value)} inputMode="decimal" />
                  <button className="btn primary" type="submit">Record Offer</button>
                </div>
              </form>

              <form onSubmit={createDeal} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                <h3 style={{ marginTop: 0 }}>Create Deal</h3>
                <div style={{ display: "grid", gap: 8 }}>
                  <select value={dealListingId} onChange={(event) => {
                    setDealListingId(event.target.value);
                    setDealOfferId("");
                  }}>
                    <option value="">Select listing</option>
                    {listings.filter((listing) => listing.listing_type === "sale").map((listing) => (
                      <option key={listing.id} value={listing.id}>{listing.title}</option>
                    ))}
                  </select>
                  <select
                    aria-label="Accepted deal offer"
                    value={dealOfferId}
                    onChange={(event) => setDealOfferId(event.target.value)}
                  >
                    <option value="">No accepted offer linked</option>
                    {offers.filter((offer) =>
                      offer.listing_id === dealListingId && offer.status === "accepted",
                    ).map((offer) => (
                      <option key={offer.id} value={offer.id}>
                        {offer.buyer_name} · {offer.currency} {offer.amount.toLocaleString()}
                      </option>
                    ))}
                  </select>
                  <button className="btn primary" type="submit">Create Deal</button>
                </div>
              </form>
            </div>
          ) : (
            <p style={{ color: "var(--text-dim)" }}>Read-only access: your organization role cannot change transactions.</p>
          )}

          {(offers.length > 0 || deals.length > 0) && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
              {offers.length > 0 && (
                <div>
                  <h3>Offers</h3>
                  {offers.map((offer) => (
                    <div key={offer.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                      <strong>{offer.buyer_name}</strong> · {offer.status}
                      <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{offer.currency} {offer.amount.toLocaleString()}</div>
                      {offer.lead_id && (
                        <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                          Enquiry: {leads.find((lead) => lead.id === offer.lead_id)?.name || "Linked enquiry"}
                        </div>
                      )}
                      <button type="button" className="btn small" style={{ marginTop: 6 }} onClick={() => void loadOfferHistory(offer.id)}>
                        View negotiation history
                      </button>
                      {offerHistory[offer.id]?.length > 0 && (
                        <div style={{ display: "grid", gap: 4, marginTop: 8, fontSize: 12 }}>
                          {offerHistory[offer.id].map((event) => (
                            <div key={event.id} style={{ color: "var(--text-dim)" }}>
                              {event.from_status ? `${event.from_status} → ` : ""}{event.to_status}
                              {event.amount != null ? ` · ${offer.currency} ${event.amount.toLocaleString()}` : ""}
                              {event.created_at ? ` · ${new Date(event.created_at).toLocaleString()}` : ""}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
              {deals.length > 0 && (
                <div>
                  <h3>Deals</h3>
                  {deals.map((deal) => (
                    <div key={deal.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                      <strong>{deal.status}</strong>
                      {deal.listing_title && <div>{deal.listing_title}</div>}
                      <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{deal.stage_notes || "Negotiation record"}</div>
                      <button
                        type="button"
                        className="btn small"
                        style={{ marginTop: 6 }}
                        onClick={() => void loadDealDocuments(deal.id)}
                      >
                        Load sale documents
                      </button>
                      {deal.participant_role === "seller" && deal.offer_id && deal.status === "negotiation" && (
                        <div style={{ display: "grid", gap: 6, maxWidth: 520, marginTop: 8 }}>
                          <input
                            aria-label={`Sale agreement title ${deal.id}`}
                            placeholder="Sale agreement draft title"
                            value={dealDocumentTitle}
                            onChange={(event) => setDealDocumentTitle(event.target.value)}
                          />
                          <textarea
                            aria-label={`Additional sale agreement terms ${deal.id}`}
                            placeholder="Additional draft terms (optional)"
                            value={dealDocumentTerms}
                            onChange={(event) => setDealDocumentTerms(event.target.value)}
                            rows={3}
                          />
                          <button
                            type="button"
                            className="btn"
                            onClick={() => void createDealDocument(deal)}
                          >
                            Create sale agreement draft
                          </button>
                        </div>
                      )}
                      {(dealDocuments[deal.id] || []).map((document) => (
                        <article
                          key={document.id}
                          aria-label={`Sale document ${document.title}`}
                          style={{ display: "grid", gap: 6, maxWidth: 620, marginTop: 10, padding: 10, border: "1px solid var(--border)", borderRadius: 8 }}
                        >
                          <strong>{document.title} · {document.status}</strong>
                          <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", fontSize: 12 }}>{document.content}</pre>
                          {document.review_note && <small>Review: {document.review_note}</small>}
                          {deal.participant_role === "seller" && document.status === "draft" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void submitDealDocument(deal, document)}
                            >
                              Submit draft for review
                            </button>
                          )}
                          {((deal.participant_role === "buyer" && document.status === "submitted")
                            || (deal.participant_role === "seller" && document.status === "counterparty_approved")) && (
                            <>
                              <textarea
                                aria-label={`Review note ${document.id}`}
                                placeholder="Review decision note (at least five characters)"
                                value={dealDocumentReviewNotes[document.id] || ""}
                                onChange={(event) => setDealDocumentReviewNotes((current) => ({
                                  ...current,
                                  [document.id]: event.target.value,
                                }))}
                                rows={2}
                              />
                              <div style={{ display: "flex", gap: 8 }}>
                                <button
                                  type="button"
                                  className="btn primary"
                                  onClick={() => void reviewDealDocument(deal, document, "approved")}
                                >
                                  {deal.participant_role === "buyer" ? "Approve as buyer" : "Finalize seller approval"}
                                </button>
                                <button
                                  type="button"
                                  className="btn"
                                  onClick={() => void reviewDealDocument(deal, document, "rejected")}
                                >
                                  Reject with note
                                </button>
                              </div>
                            </>
                          )}
                          {deal.participant_role === "seller" && deal.status === "documents" && document.status === "approved" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void transitionDeal(deal, "closing")}
                            >
                              Move deal to closing
                            </button>
                          )}
                          {deal.participant_role === "seller" && deal.status === "closing" && document.status === "approved" && !document.executed_copy_document_id && (
                            <>
                              <label>
                                Attach executed agreement PDF (signature not verified)
                                <input
                                  aria-label={`Executed sale agreement PDF ${deal.id}`}
                                  type="file"
                                  accept="application/pdf,.pdf"
                                  onChange={(event) => setDealExecutedFiles((current) => ({
                                    ...current,
                                    [deal.id]: event.target.files?.[0] || null,
                                  }))}
                                />
                              </label>
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void attachExecutedDealCopy(deal, document)}
                              >
                                Upload and attach executed copy
                              </button>
                            </>
                          )}
                          {document.executed_copy_document_id && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void downloadExecutedDealCopy(deal, document)}
                            >
                              Download executed copy
                            </button>
                          )}
                          {deal.participant_role === "seller" && deal.status === "closing" && document.executed_copy_document_id && (
                            <button
                              type="button"
                              className="btn primary"
                              onClick={() => void transitionDeal(deal, "closed")}
                            >
                              Mark deal complete (manual record)
                            </button>
                          )}
                        </article>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {section === "messages" && (
        <section aria-label="Property messages" style={{ display: "grid", gap: 12, gridTemplateColumns: "minmax(220px, 300px) 1fr" }}>
          <aside style={{ display: "grid", gap: 8, alignContent: "start" }}>
            <h3 style={{ marginTop: 0 }}>Messages</h3>
            <form onSubmit={createPropertyConversation} style={{ display: "grid", gap: 8, border: "1px solid var(--border)", borderRadius: 12, padding: 12 }}>
              <input placeholder="Participant user ID" value={conversationParticipantId} onChange={(event) => setConversationParticipantId(event.target.value)} />
              <input placeholder="Subject" value={conversationSubject} onChange={(event) => setConversationSubject(event.target.value)} />
              <button className="btn" type="submit">Start conversation</button>
            </form>
            {propertyConversations.map((conversation) => (
              <button
                key={conversation.id}
                type="button"
                className={selectedConversationId === conversation.id ? "btn primary" : "btn"}
                onClick={() => void openPropertyConversation(conversation.id)}
              >
                {conversation.subject || "Property conversation"}
              </button>
            ))}
            {propertyConversations.length === 0 && <p style={{ color: "var(--text-dim)" }}>No property conversations yet.</p>}
          </aside>
          <div>
            <h3 style={{ marginTop: 0 }}>Conversation</h3>
            <div style={{ display: "grid", gap: 8, minHeight: 180 }}>
              {propertyMessages.map((message) => (
                <article key={message.id} style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 10 }}>
                  {message.content}
                  {message.attachment_document_ids.length > 0 && (
                    <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Attachments: {message.attachment_document_ids.length}</div>
                  )}
                </article>
              ))}
              {selectedConversationId && propertyMessages.length === 0 && <p style={{ color: "var(--text-dim)" }}>No messages yet.</p>}
            </div>
            <form onSubmit={sendPropertyMessage} style={{ display: "flex", gap: 8, marginTop: 10 }}>
              <input placeholder="Write a message" value={messageText} onChange={(event) => setMessageText(event.target.value)} style={{ flex: 1 }} />
              <button className="btn primary" type="submit" disabled={!selectedConversationId}>Send</button>
            </form>
          </div>
        </section>
      )}

      {section === "documents" && (
        <section aria-label="Property documents" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>Property documents</h3>
          <p style={{ color: "var(--text-dim)" }}>
            Documents are private records linked to uploaded Jalora documents. Public listing media never exposes these files.
          </p>
          <form onSubmit={uploadPropertyDocument} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <h4 style={{ margin: 0 }}>Upload and link a private property document</h4>
            <input
              type="file"
              accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,.jpg,.jpeg,.png,.webp"
              onChange={(event) => setPropertyDocumentFile(event.target.files?.[0] || null)}
            />
            <select value={propertyDocumentCategory} onChange={(event) => setPropertyDocumentCategory(event.target.value)}>
              <option value="ownership">Ownership</option>
              <option value="listing_authority">Listing authority</option>
              <option value="agency_agreement">Agency agreement</option>
              <option value="sale_agreement">Sale agreement</option>
              <option value="lease">Lease</option>
              <option value="inspection">Inspection</option>
              <option value="valuation">Valuation</option>
              <option value="building_plan">Building plan</option>
              <option value="receipt">Receipt</option>
              <option value="maintenance">Maintenance</option>
              <option value="tenant">Tenant</option>
              <option value="transaction">Transaction</option>
              <option value="other">Other</option>
            </select>
            <select value={propertyDocumentListingId} onChange={(event) => setPropertyDocumentListingId(event.target.value)}>
              <option value="">No linked listing</option>
              {myListings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
            </select>
            <button type="submit" className="btn primary">Upload and link</button>
          </form>
          {propertyDocuments.length === 0 && <p style={{ color: "var(--text-dim)" }}>No property document records.</p>}
          {propertyDocuments.map((document) => (
            <article key={document.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12 }}>
              <strong>{document.filename}</strong> · {document.category} · {document.status}
              {document.expires_at && <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Expires: {new Date(document.expires_at).toLocaleString()}</div>}
              {document.notes && <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{document.notes}</div>}
            </article>
          ))}
        </section>
      )}

      {section === "market-intelligence" && (
        <section aria-label="Market Intelligence" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>Market intelligence</h3>
          {marketData && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
              <div><strong>{String(marketData.sample_size ?? 0)}</strong><div>Accessible active listings</div></div>
              <div><strong>{marketData.average_asking_price == null ? "Not available" : String(marketData.average_asking_price)}</strong><div>Average asking price</div></div>
              <div><strong>{marketData.minimum_asking_price == null ? "Not available" : String(marketData.minimum_asking_price)}</strong><div>Minimum asking price</div></div>
              <div><strong>{marketData.maximum_asking_price == null ? "Not available" : String(marketData.maximum_asking_price)}</strong><div>Maximum asking price</div></div>
            </div>
          )}
          {marketData && (
            <p style={{ color: "var(--text-dim)" }}>
              Asking-price observations from active accessible listings; not completed transactions or guaranteed market trends.
            </p>
          )}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
            <form onSubmit={calculateMortgage} style={{ display: "grid", gap: 8, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Mortgage estimate</h4>
              <input type="number" min="0" step="any" placeholder="Principal" value={mortgagePrincipal} onChange={(event) => setMortgagePrincipal(event.target.value)} />
              <input type="number" min="0" max="100" step="any" placeholder="Annual interest rate (%)" value={mortgageRate} onChange={(event) => setMortgageRate(event.target.value)} />
              <input type="number" min="1" max="50" step="1" placeholder="Term (years)" value={mortgageYears} onChange={(event) => setMortgageYears(event.target.value)} />
              <button className="btn" type="submit">Calculate</button>
              {mortgageResult && (
                <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
                  Monthly: {String(mortgageResult.monthly_payment)} · Total interest: {String(mortgageResult.total_interest)}
                  <div>{String(mortgageResult.disclaimer)}</div>
                </div>
              )}
            </form>
            <form onSubmit={calculateYield} style={{ display: "grid", gap: 8, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Rental yield estimate</h4>
              <input type="number" min="0" step="any" placeholder="Purchase price" value={yieldPrice} onChange={(event) => setYieldPrice(event.target.value)} />
              <input type="number" min="0" step="any" placeholder="Annual rent" value={yieldRent} onChange={(event) => setYieldRent(event.target.value)} />
              <input type="number" min="0" step="any" placeholder="Annual expenses" value={yieldExpenses} onChange={(event) => setYieldExpenses(event.target.value)} />
              <button className="btn" type="submit">Calculate</button>
              {yieldResult && (
                <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
                  Gross yield: {String(yieldResult.gross_yield_percent)}% · Net yield: {String(yieldResult.net_yield_percent)}%
                </div>
              )}
            </form>
          </div>
        </section>
      )}

      {section === "ai-assistant" && (
        <section aria-label="AI Real Estate Assistant" style={{ display: "grid", gap: 12, maxWidth: 760 }}>
          <h3 style={{ marginTop: 0 }}>AI Real Estate Assistant</h3>
          <p style={{ color: "var(--text-dim)" }}>
            Ask about accessible listings, leads, viewings or maintenance. Answers are deterministic summaries of actual database records.
          </p>
          <form onSubmit={askRealEstateAI} style={{ display: "flex", gap: 8, alignItems: "start" }}>
            <input
              aria-label="Real Estate question"
              placeholder="Find houses in Mombasa"
              value={aiQuestion}
              onChange={(event) => setAiQuestion(event.target.value)}
              style={{ flex: 1 }}
              maxLength={2000}
            />
            <button className="btn primary" type="submit">Ask</button>
          </form>
          {aiAnswer && (
            <article style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, whiteSpace: "pre-wrap" }}>
              {aiAnswer}
              {aiSources.length > 0 && (
                <div style={{ marginTop: 10, color: "var(--text-dim)", fontSize: 12 }}>
                  Data sources: {aiSources.join(", ")}
                </div>
              )}
            </article>
          )}
        </section>
      )}

      {section === "property-management" && (
        <section aria-label="Property management" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>Property management</h3>
          {managementSummary && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
              <div><strong>{managementSummary.active_leases ?? 0}</strong><div>Active leases</div></div>
              <div><strong>{managementSummary.overdue_rent_records ?? 0}</strong><div>Overdue rent records</div></div>
              <div><strong>{managementSummary.open_maintenance_requests ?? 0}</strong><div>Open maintenance requests</div></div>
              <div><strong>{managementSummary.lease_count ?? 0}</strong><div>Total leases</div></div>
            </div>
          )}
          {financialSummary.length > 0 && (
            <section aria-label="Landlord financial summary" style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ marginTop: 0 }}>Recorded cash flow (all time)</h4>
              <small>Manual rent allocations and owner-entered expenses only. Totals are grouped by currency; maintenance costs are excluded to avoid double counting.</small>
              <div style={{ display: "grid", gap: 6, marginTop: 8 }}>
                {financialSummary.map((row) => (
                  <div key={row.currency}>
                    <strong>{row.currency}</strong> · Income {row.recorded_rent_income} · Expenses {row.recorded_expenses} · Net {row.net_recorded_cash_flow}
                  </div>
                ))}
              </div>
            </section>
          )}
          <form onSubmit={downloadRentPaymentReport} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <h4 style={{ margin: 0 }}>Export rent payment report</h4>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
              <label>
                Start date
                <input aria-label="Report start date" type="date" value={rentReportStartDate} onChange={(event) => setRentReportStartDate(event.target.value)} />
              </label>
              <label>
                End date
                <input aria-label="Report end date" type="date" value={rentReportEndDate} onChange={(event) => setRentReportEndDate(event.target.value)} />
              </label>
              <label>
                Currency
                <input aria-label="Report currency" placeholder="Any currency" maxLength={3} value={rentReportCurrency} onChange={(event) => setRentReportCurrency(event.target.value)} />
              </label>
            </div>
            <small style={{ color: "var(--text-dim)" }}>Dates are inclusive UTC calendar dates. Amounts remain in their original currency; no conversion is applied.</small>
            <button className="btn" type="submit" disabled={rentReportDownloading}>
              {rentReportDownloading ? "Preparing report…" : "Download CSV"}
            </button>
          </form>
          <form onSubmit={downloadRentArrearsReport} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <h4 style={{ margin: 0 }}>Export rent arrears report</h4>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
              <label>
                As-of date
                <input aria-label="Arrears report as-of date" type="date" value={arrearsReportAsOfDate} onChange={(event) => setArrearsReportAsOfDate(event.target.value)} />
              </label>
              <label>
                Currency
                <input aria-label="Arrears report currency" placeholder="Any currency" maxLength={3} value={arrearsReportCurrency} onChange={(event) => setArrearsReportCurrency(event.target.value)} />
              </label>
            </div>
            <small style={{ color: "var(--text-dim)" }}>Includes unpaid schedules due on or before the selected inclusive UTC date. Balances remain in their original currency; no conversion is applied.</small>
            <button className="btn" type="submit" disabled={arrearsReportDownloading}>
              {arrearsReportDownloading ? "Preparing report…" : "Download arrears CSV"}
            </button>
          </form>
          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createPropertyExpense} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Record property expense</h4>
              <select
                aria-label="Expense property"
                value={expensePropertyId}
                onChange={(event) => {
                  const propertyId = event.target.value;
                  setExpensePropertyId(propertyId);
                  setExpenseCurrency(myListings.find((listing) => listing.id === propertyId)?.currency || "KES");
                }}
              >
                <option value="">Select property</option>
                {myListings.map((listing) => (
                  <option key={listing.id} value={listing.id}>{listing.title}</option>
                ))}
              </select>
              <select
                aria-label="Expense category"
                value={expenseCategory}
                onChange={(event) => setExpenseCategory(event.target.value)}
              >
                <option value="tax">Tax</option>
                <option value="insurance">Insurance</option>
                <option value="utility">Utility</option>
                <option value="maintenance">Maintenance</option>
                <option value="management_fee">Management fee</option>
                <option value="capital_improvement">Capital improvement</option>
                <option value="other">Other</option>
              </select>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8 }}>
                <input aria-label="Expense amount" type="number" min="0.01" step="0.01" value={expenseAmount} onChange={(event) => setExpenseAmount(event.target.value)} placeholder="Amount" />
                <input aria-label="Expense currency" maxLength={3} value={expenseCurrency} onChange={(event) => setExpenseCurrency(event.target.value)} placeholder="KES" />
                <input aria-label="Expense date" type="date" value={expenseDate} onChange={(event) => setExpenseDate(event.target.value)} />
              </div>
              <input aria-label="Expense reference" value={expenseReference} onChange={(event) => setExpenseReference(event.target.value)} placeholder="Reference (optional)" />
              <textarea aria-label="Expense notes" value={expenseNotes} onChange={(event) => setExpenseNotes(event.target.value)} placeholder="Notes (optional)" rows={2} />
              <small>Expense records are entered by the property manager; keep supporting receipts. Voiding preserves an audit record.</small>
              <button className="btn primary" type="submit" disabled={expenseSaving}>
                {expenseSaving ? "Recording…" : "Record expense"}
              </button>
            </form>
          )}
          <div aria-label="Landlord reports" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <button type="button" className="btn" disabled={landlordReportDownloading !== null} onClick={() => void downloadLandlordReport("expenses")}>
              {landlordReportDownloading === "expenses" ? "Preparing expenses…" : "Download expense CSV"}
            </button>
            <button type="button" className="btn" disabled={landlordReportDownloading !== null} onClick={() => void downloadLandlordReport("portfolio")}>
              {landlordReportDownloading === "portfolio" ? "Preparing portfolio…" : "Download portfolio CSV"}
            </button>
            <button type="button" className="btn" disabled={landlordReportDownloading !== null} onClick={() => void downloadLandlordReport("maintenance")}>
              {landlordReportDownloading === "maintenance" ? "Preparing maintenance…" : "Download maintenance CSV"}
            </button>
          </div>
          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createLease} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Record lease</h4>
              <select
                aria-label="Lease enquiry (optional)"
                value={leaseLeadId}
                onChange={(event) => {
                  const leadId = event.target.value;
                  const lead = leads.find((item) => item.id === leadId);
                  setLeaseLeadId(leadId);
                  if (lead) {
                    if (lead.listing_id) setLeasePropertyId(lead.listing_id);
                    setLeaseTenantName(lead.name);
                    setLeaseTenantEmail(lead.email);
                    setLeaseTenantPhone(lead.phone);
                  }
                }}
              >
                <option value="">Start without an enquiry</option>
                {leads.filter((lead) =>
                  lead.listing_id
                  && lead.stage !== "lost"
                  && !leases.some((lease) => lease.lead_id === lead.id),
                ).map((lead) => (
                  <option key={lead.id} value={lead.id}>
                    {lead.name} · {propertyLabel(lead.listing_id)}
                  </option>
                ))}
              </select>
              <select value={leasePropertyId} onChange={(event) => setLeasePropertyId(event.target.value)}>
                <option value="">Select property</option>
                {myListings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
              </select>
              <input placeholder="Tenant name" value={leaseTenantName} onChange={(event) => setLeaseTenantName(event.target.value)} />
              <input aria-label="Lease tenant email" type="email" placeholder="Tenant email (optional)" value={leaseTenantEmail} onChange={(event) => setLeaseTenantEmail(event.target.value)} />
              <input aria-label="Lease tenant phone" type="tel" placeholder="Tenant phone (optional)" value={leaseTenantPhone} onChange={(event) => setLeaseTenantPhone(event.target.value)} />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
                <input aria-label="Lease start" type="datetime-local" value={leaseStart} onChange={(event) => setLeaseStart(event.target.value)} />
                <input aria-label="Lease end" type="datetime-local" value={leaseEnd} onChange={(event) => setLeaseEnd(event.target.value)} />
                <input aria-label="Monthly rent" type="number" min="0" step="any" placeholder="Monthly rent" value={leaseRent} onChange={(event) => setLeaseRent(event.target.value)} />
              </div>
              <button className="btn primary" type="submit">Create lease record</button>
            </form>
          )}

          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createLeaseRenewalOffer} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Offer lease renewal</h4>
              <select value={renewalLeaseId} onChange={(event) => setRenewalLeaseId(event.target.value)}>
                <option value="">Select active lease</option>
                {leases.filter((lease) => lease.status === "active").map((lease) => (
                  <option key={lease.id} value={lease.id}>{lease.tenant_name} · {lease.currency} {lease.rent_amount.toLocaleString()}</option>
                ))}
              </select>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
                <input aria-label="Renewal end date" type="datetime-local" value={renewalEnd} onChange={(event) => setRenewalEnd(event.target.value)} />
                <input aria-label="Renewal rent" type="number" min="0" step="any" placeholder="Revised monthly rent" value={renewalRent} onChange={(event) => setRenewalRent(event.target.value)} />
              </div>
              <textarea aria-label="Renewal terms notes" placeholder="Renewal terms or message" value={renewalNote} onChange={(event) => setRenewalNote(event.target.value)} rows={3} />
              <button className="btn primary" type="submit">Create renewal offer</button>
            </form>
          )}

          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createTenant} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Register tenant</h4>
              <input placeholder="Tenant name" value={tenantName} onChange={(event) => setTenantName(event.target.value)} />
              <input placeholder="Tenant email" value={tenantEmail} onChange={(event) => setTenantEmail(event.target.value)} />
              <input placeholder="Tenant phone" value={tenantPhone} onChange={(event) => setTenantPhone(event.target.value)} />
              <select value={tenantPropertyId} onChange={(event) => setTenantPropertyId(event.target.value)}>
                <option value="">Property (optional)</option>
                {myListings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
              </select>
              <select value={tenantLeaseId} onChange={(event) => setTenantLeaseId(event.target.value)}>
                <option value="">Lease (optional)</option>
                {leases.map((lease) => <option key={lease.id} value={lease.id}>{lease.tenant_name}</option>)}
              </select>
              <button type="submit" className="btn primary">Create tenant</button>
            </form>
          )}

          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={createRentSchedule} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Create rent schedule</h4>
              <select value={rentScheduleLeaseId} onChange={(event) => setRentScheduleLeaseId(event.target.value)}>
                <option value="">Select lease</option>
                {leases.map((lease) => (
                  <option key={lease.id} value={lease.id}>
                    {lease.tenant_name} — {lease.currency} {lease.rent_amount.toLocaleString()}
                  </option>
                ))}
              </select>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8 }}>
                <input aria-label="Rent period start" type="datetime-local" value={rentScheduleStart} onChange={(event) => setRentScheduleStart(event.target.value)} />
                <input aria-label="Rent period end" type="datetime-local" value={rentScheduleEnd} onChange={(event) => setRentScheduleEnd(event.target.value)} />
                <input aria-label="Rent due date" type="datetime-local" value={rentScheduleDue} onChange={(event) => setRentScheduleDue(event.target.value)} />
              </div>
              <button type="submit" className="btn primary">Create scheduled rent</button>
            </form>
          )}

          {capabilities?.capabilities.can_manage_listings && (
            <form onSubmit={recordRentPayment} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Record manual rent payment</h4>
              <select value={rentPaymentScheduleId} onChange={(event) => setRentPaymentScheduleId(event.target.value)}>
                <option value="">Select rent period</option>
                {rentSchedules.map((schedule) => (
                  <option key={schedule.id} value={schedule.id}>
                    {schedule.currency} {schedule.amount_due.toLocaleString()} due {new Date(schedule.due_date).toLocaleDateString()} ({schedule.status})
                  </option>
                ))}
              </select>
              <input aria-label="Recorded payment amount" type="number" min="0" step="any" placeholder="Recorded amount" value={rentPaymentAmount} onChange={(event) => setRentPaymentAmount(event.target.value)} />
              <small style={{ color: "var(--text-dim)" }}>This is a manual record, not a confirmed bank or mobile-money transaction.</small>
              <button type="submit" className="btn primary">Record manual payment</button>
            </form>
          )}

          <form onSubmit={createMaintenanceRequest} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <h4 style={{ margin: 0 }}>Submit maintenance request</h4>
            <select
              aria-label="Maintenance property"
              value={maintenancePropertyId}
              onChange={(event) => {
                setMaintenancePropertyId(event.target.value);
                setMaintenanceAttachmentDocumentIds([]);
              }}
            >
              <option value="">Select property</option>
              {myListings.map((listing) => <option key={listing.id} value={listing.id}>{listing.title}</option>)}
            </select>
            <select
              aria-label="Maintenance lease"
              value={maintenanceLeaseId}
              onChange={(event) => setMaintenanceLeaseId(event.target.value)}
            >
              <option value="">Lease (optional)</option>
              {leases.filter((lease) => !maintenancePropertyId || lease.property_id === maintenancePropertyId).map((lease) => (
                <option key={lease.id} value={lease.id}>{lease.tenant_name}</option>
              ))}
            </select>
            <input aria-label="Maintenance title" placeholder="Issue title" value={maintenanceTitle} onChange={(event) => setMaintenanceTitle(event.target.value)} />
            <textarea aria-label="Maintenance description" placeholder="Describe the problem" value={maintenanceDescription} onChange={(event) => setMaintenanceDescription(event.target.value)} rows={3} />
            <select aria-label="Maintenance category" value={maintenanceCategory} onChange={(event) => setMaintenanceCategory(event.target.value)}>
              <option value="general">General</option>
              <option value="plumbing">Plumbing</option>
              <option value="electrical">Electrical</option>
              <option value="security">Security</option>
              <option value="appliance">Appliance</option>
              <option value="structural">Structural</option>
              <option value="cleaning">Cleaning</option>
              <option value="other">Other</option>
            </select>
            <select aria-label="Maintenance urgency" value={maintenanceUrgency} onChange={(event) => setMaintenanceUrgency(event.target.value as "low" | "normal" | "high" | "critical")}>
              <option value="low">Low</option>
              <option value="normal">Normal</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
            <label style={{ display: "grid", gap: 4 }}>
              <span>Supporting evidence already uploaded for this property</span>
              <select
                aria-label="Maintenance evidence documents"
                multiple
                value={maintenanceAttachmentDocumentIds}
                onChange={(event) => setMaintenanceAttachmentDocumentIds(
                  Array.from(event.target.selectedOptions, (option) => option.value),
                )}
              >
                {propertyDocuments
                  .filter((document) =>
                    document.listing_id === maintenancePropertyId
                    && document.owner_user_id === capabilities?.user_id,
                  )
                  .map((document) => (
                    <option key={document.id} value={document.document_id}>
                      {document.filename} · {document.category}
                    </option>
                  ))}
              </select>
              <small>Upload and link documents in Property Documents first. Only your ready documents linked to this property can be attached.</small>
            </label>
            <button className="btn" type="submit">Submit request</button>
          </form>

          {leaseRenewals.length > 0 && (
            <div role="status" aria-label="Lease renewals" style={{ border: "1px solid var(--warn)", borderRadius: 12, padding: 14, background: "color-mix(in srgb, var(--warn) 8%, var(--panel))" }}>
              <h4 style={{ marginBottom: 8 }}>Lease renewals due within 90 days</h4>
              <div style={{ display: "grid", gap: 7 }}>
                {leaseRenewals.map((lease) => (
                  <div key={lease.id} style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                    <strong>{lease.tenant_name}</strong>
                    <span>{lease.urgency} · {lease.days_remaining} day(s) remaining · ends {new Date(lease.end_date).toLocaleDateString()}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {leaseRenewalOffers.length > 0 && (
            <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ marginBottom: 8 }}>Lease renewal offers</h4>
              <div style={{ display: "grid", gap: 8 }}>
                {leaseRenewalOffers.map((offer) => (
                  <div key={offer.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", borderBottom: "1px solid var(--border)", paddingBottom: 8 }}>
                    <div>
                      <strong>{offer.tenant_name}</strong> · {offer.status}
                      <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                        {offer.terms.currency || "KES"} {(offer.terms.rent_amount || 0).toLocaleString()} · ends {offer.terms.end_date ? new Date(offer.terms.end_date).toLocaleDateString() : "Not set"}
                      </div>
                    </div>
                    {offer.status === "sent" && capabilities?.capabilities.can_manage_listings && (
                      <div style={{ display: "flex", gap: 6 }}>
                        <button type="button" className="btn primary" onClick={() => void respondToLeaseRenewalOffer(offer, "accepted")}>Record accepted</button>
                        <button type="button" className="btn" onClick={() => void respondToLeaseRenewalOffer(offer, "rejected")}>Record rejected</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
            <div>
              <h4>Leases</h4>
              {leases.length === 0 && <p style={{ color: "var(--text-dim)" }}>No lease records.</p>}
              {leases.map((lease) => (
                <div key={lease.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                  <strong>{lease.tenant_name}</strong> · {lease.status}
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                    Property: {propertyLabel(lease.property_id)} · {lease.currency} {lease.rent_amount.toLocaleString()}
                  </div>
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                    {lease.tenant_email || "No email"} · {lease.tenant_phone || "No phone"} · {new Date(lease.start_date).toLocaleDateString()} – {new Date(lease.end_date).toLocaleDateString()}
                  </div>
                  {lease.tenant_account_linked ? (
                    <div style={{ display: "grid", gap: 6, marginTop: 6 }}>
                      <small role="status">Tenant account linked</small>
                      {capabilities?.capabilities.can_manage_listings && (
                        <button
                          type="button"
                          className="btn"
                          onClick={() => void unlinkTenantAccount(lease)}
                        >
                          Unlink tenant account
                        </button>
                      )}
                    </div>
                  ) : capabilities?.capabilities.can_manage_listings ? (
                    <div style={{ display: "grid", gap: 6, marginTop: 6 }}>
                      <button
                        type="button"
                        className="btn"
                        disabled={tenantInvitationLoadingId === lease.id}
                        onClick={() => void createTenantInvitation(lease)}
                      >
                        {tenantInvitationLoadingId === lease.id
                          ? "Creating invitation…"
                          : tenantInvitations[lease.id]
                            ? "Replace tenant invitation"
                            : "Create tenant portal invitation"}
                      </button>
                      {tenantInvitations[lease.id] && (
                        <div style={{ display: "grid", gap: 4 }}>
                          <label>
                            One-time tenant invitation code
                            <input
                              aria-label={`Tenant invitation token for ${lease.tenant_name}`}
                              readOnly
                              value={tenantInvitations[lease.id].token}
                            />
                          </label>
                          <small style={{ color: "var(--text-dim)" }}>
                            Expires {new Date(tenantInvitations[lease.id].expires_at).toLocaleString()}. Share manually and only with the intended tenant; creating a replacement invalidates this code.
                          </small>
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
            <div>
              <h4>Rent schedules</h4>
              {rentSchedules.length === 0 && <p style={{ color: "var(--text-dim)" }}>No scheduled rent periods.</p>}
              {rentSchedules.map((schedule) => (
                <div key={schedule.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                  <strong>{schedule.currency} {schedule.amount_due.toLocaleString()}</strong> · {schedule.status}
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                    Due {new Date(schedule.due_date).toLocaleDateString()} · paid {schedule.currency} {schedule.amount_paid.toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
            <div>
              <h4>Tenants</h4>
              {tenants.length === 0 && <p style={{ color: "var(--text-dim)" }}>No tenant records.</p>}
              {tenants.map((tenant) => (
                <div key={tenant.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                  <strong>{tenant.name}</strong> · {tenant.status}
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                    {tenant.email || "No email"} · {tenant.phone || "No phone"}
                  </div>
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                    Property: {propertyLabel(tenant.property_id || leases.find((lease) => lease.id === tenant.lease_id)?.property_id)}
                    {" · "}Lease: {tenantLeaseLabel(tenant)}
                  </div>
                </div>
              ))}
            </div>
            <div>
              <h4>Maintenance</h4>
              {maintenanceRequests.length === 0 && <p style={{ color: "var(--text-dim)" }}>No maintenance requests.</p>}
              {maintenanceRequests.map((request) => (
                <div key={request.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
                  <strong>{request.title}</strong> · {request.status} · {request.urgency}
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Category: {request.category}</div>
                  <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{request.description}</div>
                  {request.attachments.map((attachment) => (
                    <button
                      key={attachment.id}
                      type="button"
                      className="btn"
                      onClick={() => void downloadMaintenanceEvidence(request.id, attachment)}
                      style={{ marginTop: 6, marginRight: 6 }}
                    >
                      Download {attachment.filename}
                    </button>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {section === "tenant-portal" && (
        <section aria-label="Tenant portal" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>My rental leases</h3>
          <p style={{ color: "var(--text-dim)", marginTop: 0 }}>
            Ask your landlord or property manager for a one-time invitation code to link a lease to this account. Rent records shown here are manually recorded by the landlord and are not proof of bank or mobile-money settlement.
          </p>
          <form onSubmit={claimTenantInvitation} style={{ display: "grid", gap: 8, maxWidth: 620 }}>
            <label>
              Tenant invitation code
              <input
                aria-label="Tenant invitation code"
                value={tenantClaimToken}
                maxLength={128}
                onChange={(event) => setTenantClaimToken(event.target.value)}
              />
            </label>
            <button type="submit" className="btn primary" disabled={tenantClaiming}>
              {tenantClaiming ? "Linking lease…" : "Link lease"}
            </button>
          </form>
          {tenantPortalError && <p role="alert">{tenantPortalError}</p>}
          {tenantPortalLoading && <p role="status">Loading your rental leases…</p>}
          {!tenantPortalLoading && tenantPortalLeases.length === 0 && !tenantPortalError && (
            <p style={{ color: "var(--text-dim)" }}>No leases are linked to this account yet.</p>
          )}
          {tenantPortalLeases.length > 0 && (
            <form
              aria-label="Report a maintenance issue"
              onSubmit={submitTenantMaintenanceRequest}
              style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}
            >
              <h4 style={{ margin: 0 }}>Report a maintenance issue</h4>
              <select
                aria-label="Maintenance lease"
                value={tenantMaintenanceLeaseId}
                onChange={(event) => setTenantMaintenanceLeaseId(event.target.value)}
                required
              >
                <option value="">Select linked lease</option>
                {tenantPortalLeases.map((lease) => (
                  <option key={lease.id} value={lease.id}>{lease.property.title}</option>
                ))}
              </select>
              <input
                aria-label="Maintenance issue title"
                value={tenantMaintenanceTitle}
                onChange={(event) => setTenantMaintenanceTitle(event.target.value)}
                placeholder="Issue title"
                required
              />
              <textarea
                aria-label="Maintenance issue description"
                value={tenantMaintenanceDescription}
                onChange={(event) => setTenantMaintenanceDescription(event.target.value)}
                placeholder="Describe the problem"
                rows={3}
                required
              />
              <label style={{ display: "grid", gap: 4 }}>
                <span>Supporting photos or documents (optional, up to 10)</span>
                <input
                  aria-label="Maintenance evidence files"
                  type="file"
                  multiple
                  accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,.jpg,.jpeg,.png,.webp"
                  onChange={(event) => {
                    const files = Array.from(event.target.files || []);
                    if (files.length > 10) {
                      onToast("Choose no more than 10 evidence files.", true);
                      event.currentTarget.value = "";
                      setTenantMaintenanceFiles([]);
                      return;
                    }
                    setTenantMaintenanceFiles(files);
                  }}
                />
              </label>
              <select
                aria-label="Maintenance issue category"
                value={tenantMaintenanceCategory}
                onChange={(event) => setTenantMaintenanceCategory(event.target.value)}
              >
                <option value="general">General</option>
                <option value="plumbing">Plumbing</option>
                <option value="electrical">Electrical</option>
                <option value="security">Security</option>
                <option value="appliance">Appliance</option>
                <option value="structural">Structural</option>
                <option value="cleaning">Cleaning</option>
                <option value="other">Other</option>
              </select>
              <select
                aria-label="Maintenance issue urgency"
                value={tenantMaintenanceUrgency}
                onChange={(event) => setTenantMaintenanceUrgency(event.target.value as "low" | "normal" | "high" | "critical")}
              >
                <option value="low">Low</option>
                <option value="normal">Normal</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
              <small>Requests are shared only with the property owner or authorized property manager; urgency does not guarantee response time.</small>
              <button className="btn primary" type="submit" disabled={tenantMaintenanceSubmitting}>
                {tenantMaintenanceSubmitting ? "Submitting…" : "Submit maintenance request"}
              </button>
            </form>
          )}
          {tenantPortalHistoryTruncated && (
            <p role="status">Showing the most recent records; older lease or rent history is not included in this view.</p>
          )}
          {tenantPortalLeases.map((lease) => (
            <article key={lease.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "grid", gap: 8 }}>
              <div>
                <h4 style={{ margin: 0 }}>{lease.property.title}</h4>
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                  {lease.property.city} · {lease.status} · {new Date(lease.start_date).toLocaleDateString()} – {new Date(lease.end_date).toLocaleDateString()}
                </div>
              </div>
              {lease.property.media_urls.length > 0 && (
                <div aria-label={`${lease.property.title} photos and videos`} style={{ display: "flex", gap: 8, overflowX: "auto" }}>
                  {lease.property.media_urls.map((url, index) => (
                    isVideoMedia(url) ? (
                      <video
                        key={`${url}-${index}`}
                        src={mediaUrl(url)}
                        aria-label={`${lease.property.title} video ${index + 1}`}
                        controls
                        preload="metadata"
                        playsInline
                        style={{ width: 220, height: 140, objectFit: "cover", borderRadius: 8, background: "#000" }}
                      />
                    ) : (
                      <img
                        key={`${url}-${index}`}
                        src={mediaUrl(url)}
                        alt={`${lease.property.title} photo ${index + 1}`}
                        loading="lazy"
                        style={{ width: 220, height: 140, objectFit: "cover", borderRadius: 8 }}
                      />
                    )
                  ))}
                </div>
              )}
              <div>
                <strong>{lease.currency} {lease.rent_amount.toLocaleString()}</strong> monthly · due day {lease.rent_due_day}
              </div>
              <div style={{ display: "grid", gap: 8 }}>
                <h5 style={{ margin: 0 }}>Rent schedule</h5>
                {lease.schedules.length === 0 && (
                  <p style={{ color: "var(--text-dim)", margin: 0 }}>No rent periods have been scheduled for this lease.</p>
                )}
                {lease.schedules.map((schedule) => (
                  <div key={schedule.id} style={{ borderTop: "1px solid var(--border)", paddingTop: 8 }}>
                    <strong>{schedule.currency} {schedule.amount_due.toLocaleString()}</strong> · {schedule.status}
                    <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                      Due {new Date(schedule.due_date).toLocaleDateString()} · recorded paid {schedule.currency} {schedule.amount_paid.toLocaleString()} · balance {schedule.currency} {schedule.balance.toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>
            </article>
          ))}
          {maintenanceRequests
            .filter((request) => request.submitted_by_user_id === capabilities?.user_id)
            .map((request) => (
              <article key={request.id} aria-label={`Maintenance request ${request.title}`} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                <strong>{request.title}</strong> · {request.status} · {request.urgency}
                <p>{request.description}</p>
                {request.attachments.map((attachment) => (
                  <button
                    key={attachment.id}
                    type="button"
                    className="btn"
                    onClick={() => void downloadMaintenanceEvidence(request.id, attachment)}
                  >
                    Download {attachment.filename}
                  </button>
                ))}
              </article>
            ))}
        </section>
      )}

      {section === "saved-searches" && (
        <section aria-label="Saved searches">
          <h3 style={{ marginTop: 0 }}>Saved searches</h3>
          {searches.length === 0 && <p style={{ color: "var(--text-dim)" }}>No saved searches yet. Save a search from Discover Properties.</p>}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {searches.map((search) => (
              <span key={search.id} style={{ border: "1px solid var(--border)", borderRadius: 999, padding: "6px 10px", fontSize: 12 }}>
                {search.name}
              </span>
            ))}
          </div>
        </section>
      )}

      {section === "verification-center" && (
        <section aria-label="Verification Centre" style={{ display: "grid", gap: 12 }}>
          <div>
            <h3 style={{ marginTop: 0 }}>Verification Centre</h3>
            <p style={{ color: "var(--text-dim)", maxWidth: 760 }}>
              Submit human-reviewable evidence for a clearly named verification scope.
              Identity checks do not establish property ownership, and submitted documents do not prove authenticity or registry status.
            </p>
          </div>

          {capabilities?.capabilities.can_submit_verification && (
            <form onSubmit={submitVerification} style={{ display: "grid", gap: 8, maxWidth: 720, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
              <h4 style={{ margin: 0 }}>Submit verification request</h4>
              <label style={{ display: "grid", gap: 4 }}>
                <span>Listing</span>
                <select value={verificationListingId} onChange={(event) => void loadListingVerifications(event.target.value)}>
                  <option value="">Select listing</option>
                  {myListings.map((listing) => (
                    <option key={listing.id} value={listing.id}>{listing.title}</option>
                  ))}
                </select>
              </label>
              <label style={{ display: "grid", gap: 4 }}>
                <span>Verification scope</span>
                <select
                  value={verificationType}
                  onChange={(event) => setVerificationType(event.target.value as VerificationCheck["verification_type"])}
                >
                  <option value="listing_authority">Listing authority</option>
                  <option value="property_existence">Property existence</option>
                  <option value="ownership_document_review">Ownership document review</option>
                  <option value="location_verification">Property location verification</option>
                  <option value="image_authenticity">Image authenticity</option>
                  <option value="duplicate_review">Duplicate listing review</option>
                  <option value="identity_verification">Identity verification</option>
                  <option value="agent_verification">Agent verification</option>
                  <option value="agency_verification">Agency verification</option>
                </select>
              </label>
              <label style={{ display: "grid", gap: 4 }}>
                <span>Evidence description</span>
                <textarea value={verificationDescription} onChange={(event) => setVerificationDescription(event.target.value)} minLength={10} maxLength={5000} rows={3} />
              </label>
              <fieldset style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 10 }}>
                <legend>Ready private documents</legend>
                {verificationDocuments.length === 0 && <p style={{ color: "var(--text-dim)", margin: 0 }}>No ready private documents are available.</p>}
                {verificationDocuments.map((document) => (
                  <label key={document.id} style={{ display: "flex", gap: 8, alignItems: "center", margin: "6px 0" }}>
                    <input
                      type="checkbox"
                      checked={selectedVerificationDocumentIds.includes(document.id)}
                      onChange={(event) => setSelectedVerificationDocumentIds((current) =>
                        event.target.checked
                          ? [...current, document.id]
                          : current.filter((documentId) => documentId !== document.id))}
                    />
                    <span>{document.filename}</span>
                  </label>
                ))}
              </fieldset>
              <button className="btn primary" type="submit" disabled={verificationLoading || !verificationListingId}>
                Submit for review
              </button>
            </form>
          )}

          {listingVerifications.length > 0 && (
            <div style={{ display: "grid", gap: 8 }}>
              <h4 style={{ margin: "8px 0 0" }}>Requests for selected listing</h4>
              {listingVerifications.map((verification) => (
                <article key={verification.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <strong>{verification.verification_type.replace(/_/g, " ")}</strong>
                    <span>{verification.status}</span>
                  </div>
                  <p style={{ marginBottom: 6 }}>{verification.evidence_description}</p>
                  {verification.decision_note && <p style={{ color: "var(--text-dim)" }}>Decision: {verification.decision_note}</p>}
                  {verification.status === "NEEDS_MORE_INFORMATION" && (
                    <button
                      className="btn"
                      type="button"
                      onClick={() => void resubmitVerification(verification.id)}
                      disabled={verificationDescription.trim().length < 10}
                    >
                      Submit additional evidence
                    </button>
                  )}
                  {verification.evidence_document_ids?.map((documentId) => {
                    const document = verificationDocuments.find((item) => item.id === documentId);
                    return document ? (
                      <button
                        key={documentId}
                        className="btn"
                        type="button"
                        onClick={() => void downloadVerificationEvidence(verification.id, document)}
                        style={{ marginRight: 6, marginTop: 6 }}
                      >
                        Download {document.filename}
                      </button>
                    ) : null;
                  })}
                </article>
              ))}
            </div>
          )}

          {capabilities?.capabilities.can_review_verifications && (
            <div style={{ display: "grid", gap: 8 }}>
              <h4 style={{ margin: "8px 0 0" }}>Reviewer queue</h4>
              {verificationQueue.length === 0 && <p style={{ color: "var(--text-dim)" }}>No verification requests await review.</p>}
              {verificationQueue.map((verification) => (
                <article key={verification.id} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <strong>{verification.verification_type.replace(/_/g, " ")}</strong>
                    <span>{verification.status}</span>
                  </div>
                  <p>{verification.evidence_description}</p>
                  <label style={{ display: "grid", gap: 4, maxWidth: 560 }}>
                    <span>Decision</span>
                    <select
                      value={verificationStatuses[verification.id] || "IN_REVIEW"}
                      onChange={(event) => setVerificationStatuses((current) => ({
                        ...current,
                        [verification.id]: event.target.value as VerificationReviewStatus,
                      }))}
                    >
                      <option value="IN_REVIEW">In review</option>
                      <option value="NEEDS_MORE_INFORMATION">Needs more information</option>
                      <option value="VERIFIED">Verified for stated scope</option>
                      <option value="REJECTED">Rejected</option>
                      <option value="EXPIRED">Expired</option>
                    </select>
                  </label>
                  <label style={{ display: "grid", gap: 4, maxWidth: 560, marginTop: 8 }}>
                    <span>Decision explanation</span>
                    <textarea
                      value={verificationNotes[verification.id] || ""}
                      onChange={(event) => setVerificationNotes((current) => ({
                        ...current,
                        [verification.id]: event.target.value,
                      }))}
                      maxLength={2000}
                      rows={3}
                    />
                  </label>
                  <button className="btn primary" type="button" style={{ marginTop: 8 }} onClick={() => void reviewVerification(verification)}>
                    Save review decision
                  </button>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {section === "developments" && (
        <section aria-label="Property developments" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>Development and unit inventory</h3>
          <form onSubmit={createDevelopment} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <input placeholder="Development name" value={developmentName} onChange={(event) => setDevelopmentName(event.target.value)} />
            <input placeholder="City" value={developmentCity} onChange={(event) => setDevelopmentCity(event.target.value)} />
            <input aria-label="Development country code" placeholder="Country (KE)" maxLength={2} value={developmentCountry} onChange={(event) => setDevelopmentCountry(event.target.value)} />
            <input aria-label="Development currency" placeholder="Currency (KES)" maxLength={3} value={developmentCurrency} onChange={(event) => setDevelopmentCurrency(event.target.value)} />
            <textarea placeholder="Development description" value={developmentDescription} onChange={(event) => setDevelopmentDescription(event.target.value)} rows={2} style={{ gridColumn: "1 / -1" }} />
            <button className="btn primary" type="submit" style={{ justifySelf: "start" }}>Create development</button>
          </form>
          <form onSubmit={createDevelopmentUnit} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 8, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <select aria-label="Development for unit" value={selectedDevelopmentId} onChange={(event) => setSelectedDevelopmentId(event.target.value)}>
              <option value="">Select development</option>
              {developments.map((development) => (
                <option key={String(development.id)} value={String(development.id)}>{String(development.name)}</option>
              ))}
            </select>
            <input aria-label="Unit reference" placeholder="Unit reference" value={unitReference} onChange={(event) => setUnitReference(event.target.value)} />
            <select aria-label="Unit type" value={unitType} onChange={(event) => setUnitType(event.target.value)}>
              <option value="apartment">Apartment</option>
              <option value="house">House</option>
              <option value="plot">Plot</option>
              <option value="office">Office</option>
              <option value="shop">Shop</option>
              <option value="warehouse">Warehouse</option>
              <option value="hotel">Hotel</option>
              <option value="mixed_use">Mixed use</option>
              <option value="other">Other</option>
            </select>
            <input aria-label="Unit bedrooms" type="number" min="0" placeholder="Bedrooms" value={unitBedrooms} onChange={(event) => setUnitBedrooms(event.target.value)} />
            <input aria-label="Unit price" type="number" min="0" step="any" placeholder="Price" value={unitPrice} onChange={(event) => setUnitPrice(event.target.value)} />
            <button className="btn primary" type="submit" style={{ justifySelf: "start" }}>Add unit</button>
          </form>
          {selectedDevelopmentId && (
            <div aria-label="Development units" style={{ display: "grid", gap: 8 }}>
              <h4 style={{ margin: 0 }}>Units</h4>
              {developmentUnits.length === 0 ? (
                <p style={{ color: "var(--text-dim)" }}>No units recorded for the selected development.</p>
              ) : (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 8 }}>
                  {developmentUnits.map((unit) => (
                    <article key={String(unit.id)} style={{ border: "1px solid var(--border)", borderRadius: 10, padding: 10 }}>
                      <strong>{String(unit.unit_reference)}</strong>
                      <div style={{ color: "var(--text-dim)", fontSize: 12 }}>
                        {String(unit.unit_type)} · {unit.bedrooms == null ? "Bedrooms not provided" : `${String(unit.bedrooms)} bedrooms`}
                      </div>
                      <div style={{ fontSize: 12, marginTop: 4 }}>
                        {unit.currency ? `${String(unit.currency)} ` : ""}{unit.price == null ? "Price not provided" : Number(unit.price).toLocaleString()} · {String(unit.availability_status)}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </div>
          )}
          {developments.length === 0 ? (
            <p style={{ color: "var(--text-dim)" }}>No developments are recorded in this workspace yet.</p>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 10 }}>
              {developments.map((development) => (
                <article key={String(development.id)} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                  <h4 style={{ margin: "0 0 6px" }}>{String(development.name)}</h4>
                  <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
                    {[development.city, development.country].filter(Boolean).join(", ") || "Location not provided"}
                  </div>
                  <p style={{ fontSize: 13 }}>{String(development.description || "No development description.")}</p>
                  <div>Status: {String(development.status)} · {String(development.construction_status || "Construction status not provided")}</div>
                  {Boolean(development.payment_plan_supported) && <div>Payment plan: supported</div>}
                </article>
              ))}
            </div>
          )}
          <p style={{ color: "var(--text-dim)", fontSize: 12 }}>
            Development units and phases are stored as distinct inventory records; availability is not treated as independently confirmed.
          </p>
        </section>
      )}

      {section === "agents" && (
        <section aria-label="Agents and agencies" style={{ display: "grid", gap: 12 }}>
          <h3 style={{ marginTop: 0 }}>Agents</h3>
          {agentProfile ? (
            <article style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxWidth: 620 }}>
              <strong>My agent profile</strong>
              <div style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 6 }}>
                Verification: {agentProfile.verification_status}
                {agentProfile.license_number ? ` · License: ${agentProfile.license_number}` : " · No license number recorded"}
              </div>
              <p style={{ marginTop: 8 }}>{agentProfile.bio || "No profile description provided."}</p>
              {agentProfile.specializations.length > 0 && (
                <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Specializations: {agentProfile.specializations.join(", ")}</div>
              )}
            </article>
          ) : (
            <p style={{ color: "var(--text-dim)" }}>No agent profile has been created yet.</p>
          )}
          <form onSubmit={saveAgentProfile} style={{ display: "grid", gap: 8, maxWidth: 620, border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
            <h4 style={{ margin: 0 }}>My agent profile</h4>
            <input placeholder="License or registration number (if applicable)" value={agentLicense} onChange={(event) => setAgentLicense(event.target.value)} />
            <textarea placeholder="Professional bio" value={agentBio} onChange={(event) => setAgentBio(event.target.value)} rows={3} />
            <input placeholder="Specializations (comma separated)" value={agentSpecializations} onChange={(event) => setAgentSpecializations(event.target.value)} />
            <button type="submit" className="btn primary">Save agent profile</button>
            <small style={{ color: "var(--text-dim)" }}>Saving this profile does not grant or imply professional verification.</small>
          </form>
          {agencyInventory && (
            <article style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, maxWidth: 620 }}>
              <strong>Agency inventory</strong>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 8, marginTop: 10 }}>
                <div><strong>{String(agencyInventory.total_listings ?? 0)}</strong><div>Listings</div></div>
                <div><strong>{String(agencyInventory.total_leads ?? 0)}</strong><div>Leads</div></div>
                <div><strong>{String(agencyInventory.upcoming_viewings ?? 0)}</strong><div>Active viewings</div></div>
                <div><strong>{String(agencyInventory.agent_profile_count ?? 0)}</strong><div>Agent profiles</div></div>
              </div>
            </article>
          )}
        </section>
      )}

      {section === "agencies" && capabilities?.capabilities.can_manage_agency && (
        <section aria-label="Agency team">
          <h3 style={{ marginTop: 0 }}>Agency team</h3>
          <p style={{ color: "var(--text-dim)" }}>Memberships and roles in the active organization.</p>
          {organizationMembers.map((member) => (
            <div key={member.id} style={{ borderBottom: "1px solid var(--border)", padding: "8px 0" }}>
              <strong>{member.user_id}</strong> · {member.role}
            </div>
          ))}
          {organizationMembers.length === 0 && <p style={{ color: "var(--text-dim)" }}>No team memberships found.</p>}
        </section>
      )}

      {section === "review-queue" && capabilities?.capabilities.can_moderate_listings && (
        <section aria-label="Listing review queue">
          <h3 style={{ marginTop: 0 }}>Listings awaiting review</h3>
          <p style={{ color: "var(--text-dim)" }}>
            Decisions require an explanation and are retained in listing history. Approval does not verify legal ownership or title documents.
          </p>
          <label style={{ display: "grid", gap: 6, maxWidth: 560, marginBottom: 12 }}>
            <span>Review explanation (required for approval or rejection)</span>
            <textarea value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} maxLength={2000} rows={3} />
          </label>
          {renderListings(reviewQueue, "No listings are awaiting review.", true)}
        </section>
      )}

      {galleryFullscreen && selectedProperty && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Full-screen property gallery"
          style={{ position: "fixed", inset: 0, zIndex: 1100, background: "rgba(2,8,23,.96)", display: "grid", placeItems: "center", padding: 16 }}
          onClick={() => setGalleryFullscreen(false)}
        >
          <div style={{ width: "min(1100px, 100%)", maxHeight: "92vh", overflowY: "auto" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <strong>{selectedProperty.title}</strong>
              <button type="button" className="btn" onClick={() => setGalleryFullscreen(false)}>Close gallery</button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 10 }}>
              {selectedPropertyImages.map((url, index) => (
                isVideoMedia(url) ? (
                  <video
                    key={`fullscreen-${url}-${index}`}
                    src={url.startsWith("/api/") ? mediaUrl(url) : url}
                    aria-label={`${selectedProperty.title} video ${index + 1}`}
                    controls
                    preload="metadata"
                    playsInline
                    style={{ width: "100%", maxHeight: 520, borderRadius: 10, background: "#000" }}
                  />
                ) : (
                  <img
                    key={`fullscreen-${url}-${index}`}
                    src={url.startsWith("/api/") ? mediaUrl(url) : url}
                    alt={`${selectedProperty.title} photo ${index + 1}`}
                    style={{ width: "100%", maxHeight: 520, objectFit: "contain", borderRadius: 10 }}
                  />
                )
              ))}
            </div>
          </div>
        </div>
      )}

      {detailLoading && (
        <div role="status" style={{ position: "fixed", inset: 0, zIndex: 1000, display: "grid", placeItems: "center", background: "rgba(0,0,0,.55)" }}>
          <div style={{ background: "var(--bg-2)", borderRadius: 12, padding: 20 }}>Loading property details…</div>
        </div>
      )}

      {selectedProperty && (
        <div style={{ position: "fixed", inset: 0, zIndex: 1000, display: "grid", placeItems: "center", padding: 16, background: "rgba(0,0,0,.6)" }}>
          <article
            role="dialog"
            aria-modal="true"
            aria-labelledby="property-detail-title"
            style={{ width: "min(900px, 100%)", maxHeight: "90vh", overflowY: "auto", background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 14, padding: 20 }}
          >
            <header style={{ display: "flex", justifyContent: "space-between", alignItems: "start", gap: 12 }}>
              <div>
                <h2 id="property-detail-title" style={{ margin: "0 0 6px" }}>{selectedProperty.title}</h2>
                <div style={{ color: "var(--text-dim)" }}>
                  {[selectedProperty.city, selectedProperty.locality].filter(Boolean).join(", ") || "Location not provided"}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button className="btn" type="button" onClick={() => void shareProperty()}>Share</button>
                {selectedPropertyImages.length > 0 && (
                  <button className="btn" type="button" onClick={() => setGalleryFullscreen(true)}>View gallery</button>
                )}
                <button className="btn" type="button" aria-label="Close property details" onClick={() => setSelectedProperty(null)}>Close</button>
              </div>
            </header>

            {selectedPropertyImages.length > 0 ? (
              <div style={{ display: "flex", gap: 8, overflowX: "auto", margin: "16px 0" }}>
                {selectedPropertyImages.map((url, index) => (
                      <div key={`${url}-${index}`} style={{ position: "relative", flex: "0 0 auto" }}>
                        {isVideoMedia(url) ? (
                          <video
                            src={url.startsWith("/api/") ? mediaUrl(url) : url}
                            aria-label={`${selectedProperty.title} video ${index + 1}`}
                            controls
                            preload="metadata"
                            playsInline
                            style={{ width: 220, height: 150, objectFit: "cover", borderRadius: 8, display: "block", background: "#000" }}
                          />
                        ) : (
                          <img src={url.startsWith("/api/") ? mediaUrl(url) : url} alt={`${selectedProperty.title} photo ${index + 1}`} loading="lazy" style={{ width: 220, height: 150, objectFit: "cover", borderRadius: 8, display: "block" }} />
                        )}
                        {selectedProperty.user_id === capabilities?.user_id && (
                          <button
                            type="button"
                            className="btn danger"
                            style={{ position: "absolute", right: 6, bottom: 6, padding: "4px 8px", fontSize: 11 }}
                            onClick={() => void deleteListingMedia(selectedProperty.id, url)}
                          >
                            Remove
                          </button>
                        )}
                      </div>
                ))}
              </div>
            ) : (
              <p style={{ color: "var(--text-dim)" }}>No property photos provided.</p>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 10 }}>
              <div><strong>Price</strong><div>{selectedProperty.price == null ? "Not provided" : `${selectedProperty.currency} ${selectedProperty.price.toLocaleString()}`}</div></div>
              <div><strong>Purpose</strong><div>{selectedProperty.listing_type}</div></div>
              <div><strong>Category</strong><div>{selectedProperty.property_type}</div></div>
              <div><strong>Status</strong><div>{selectedProperty.status}</div></div>
              <div><strong>Bedrooms</strong><div>{selectedProperty.bedrooms ?? "Not provided"}</div></div>
              <div><strong>Bathrooms</strong><div>{selectedProperty.bathrooms ?? "Not provided"}</div></div>
              <div><strong>Area</strong><div>{selectedProperty.area_sqm == null ? "Not provided" : `${selectedProperty.area_sqm} m²`}</div></div>
              {selectedProperty.land_area_sqm != null && <div><strong>Land area</strong><div>{selectedProperty.land_area_sqm} m²</div></div>}
              {selectedProperty.toilets != null && <div><strong>Toilets</strong><div>{selectedProperty.toilets}</div></div>}
              {selectedProperty.living_rooms != null && <div><strong>Living rooms</strong><div>{selectedProperty.living_rooms}</div></div>}
              {selectedProperty.floors != null && <div><strong>Floors</strong><div>{selectedProperty.floors}</div></div>}
              {selectedProperty.parking_spaces != null && <div><strong>Parking</strong><div>{selectedProperty.parking_spaces} spaces</div></div>}
              {selectedProperty.year_built != null && <div><strong>Year built</strong><div>{selectedProperty.year_built}</div></div>}
              {selectedProperty.furnishing_status && <div><strong>Furnishing</strong><div>{selectedProperty.furnishing_status}</div></div>}
              {selectedProperty.property_condition && <div><strong>Condition</strong><div>{selectedProperty.property_condition}</div></div>}
              {selectedProperty.address && <div><strong>Address</strong><div>{selectedProperty.address}</div></div>}
            </div>
            <p><strong>Description</strong><br />{selectedProperty.description?.trim() || "No description provided."}</p>
            <p><strong>Amenities</strong><br />{selectedProperty.amenities?.length ? selectedProperty.amenities.join(", ") : "Not provided"}</p>
            {similarProperties.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <h3 style={{ marginBottom: 8 }}>Similar properties</h3>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
                  {similarProperties.map((property) => (
                    <button
                      key={property.id}
                      type="button"
                      className="btn"
                      style={{ textAlign: "left", minHeight: 72 }}
                      onClick={() => void openProperty(property.id)}
                    >
                      <strong>{property.title}</strong>
                      <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 4 }}>
                        {[property.city, property.locality].filter(Boolean).join(", ") || "Location not provided"}
                      </div>
                      <div style={{ fontSize: 12, marginTop: 4 }}>
                        {property.currency} {property.price == null ? "Price not provided" : property.price.toLocaleString()}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
            <p style={{ color: "var(--text-dim)", fontSize: 12 }}>
              Recorded verification status: {selectedProperty.verification_status}. This status is not proof of legal ownership or title authenticity.
            </p>
            {selectedProperty.status === "active" && (
              <form onSubmit={submitListingReport} style={{ display: "grid", gap: 8, maxWidth: 560, marginTop: 12, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
                <h3 style={{ margin: 0 }}>Report a concern</h3>
                <select value={listingReportCategory} onChange={(event) => setListingReportCategory(event.target.value)}>
                  <option value="fake_listing">Fake or non-existent listing</option>
                  <option value="stolen_photos">Stolen photographs</option>
                  <option value="unauthorized_agent">Unauthorized agent</option>
                  <option value="false_ownership">False ownership claim</option>
                  <option value="hidden_charges">Hidden charges</option>
                  <option value="bait_and_switch">Bait and switch</option>
                  <option value="inaccurate_location">Inaccurate location</option>
                  <option value="duplicate_listing">Duplicate listing</option>
                  <option value="already_unavailable">Already sold or rented</option>
                  <option value="misleading_description">Misleading description</option>
                  <option value="other">Other concern</option>
                </select>
                <textarea
                  placeholder="Describe the concern"
                  value={listingReportDescription}
                  onChange={(event) => setListingReportDescription(event.target.value)}
                  minLength={10}
                  maxLength={5000}
                  rows={3}
                />
                <button className="btn" type="submit">Submit listing report</button>
              </form>
            )}

            {selectedProperty.status === "active" && (
              selectedProperty.jalora_transaction_authorized === true ? (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16, marginTop: 16 }}>
                  <form onSubmit={sendPropertyEnquiry} style={{ display: "grid", gap: 8 }}>
                    <h3 style={{ margin: 0 }}>Enquire through Jalora</h3>
                    <input aria-label="Your name" placeholder="Your name" value={detailName} onChange={(event) => setDetailName(event.target.value)} />
                    <input aria-label="Email" placeholder="Email" type="email" value={detailEmail} onChange={(event) => setDetailEmail(event.target.value)} />
                    <input aria-label="Phone" placeholder="Phone" value={detailPhone} onChange={(event) => setDetailPhone(event.target.value)} />
                    <button className="btn primary" type="submit">Submit enquiry</button>
                    {detailLeadId && <span role="status" style={{ color: "var(--text-dim)" }}>Enquiry recorded in the owner's Jalora workspace; delivery is not confirmed.</span>}
                  </form>

                  <form onSubmit={requestPropertyViewing} style={{ display: "grid", gap: 8 }}>
                    <h3 style={{ margin: 0 }}>Request a viewing</h3>
                    <input type="datetime-local" aria-label="Requested viewing time" value={detailViewingAt} onChange={(event) => setDetailViewingAt(event.target.value)} />
                    <button className="btn primary" type="submit" disabled={!detailLeadId}>Request viewing</button>
                    {!detailLeadId && <span style={{ color: "var(--text-dim)", fontSize: 12 }}>Submit an enquiry first so the owner can respond.</span>}
                  </form>
                  <p style={{ gridColumn: "1 / -1", color: "var(--text-dim)", fontSize: 12, margin: 0 }}>
                    Jalora records enquiries and viewing requests for this listing. Offers are recorded by the listing owner or agency; Jalora does not process property payments or confirm a completed sale or rental.
                  </p>
                </div>
              ) : selectedProperty.external_transaction_url ? (
                <section style={{ marginTop: 16, borderTop: "1px solid var(--border)", paddingTop: 12 }}>
                  <h3>Continue with the owner-approved platform</h3>
                  <p style={{ color: "var(--text-dim)" }}>
                    The owner has not authorized Jalora to handle this transaction. Continue on the owner's approved platform.
                  </p>
                  <a
                    className="btn primary"
                    href={selectedProperty.external_transaction_url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open owner-approved platform
                  </a>
                </section>
              ) : (
                <p style={{ marginTop: 16, color: "var(--text-dim)" }}>
                  The owner has not authorized Jalora to handle this transaction and has not provided an approved external platform link.
                </p>
              )
            )}
          </article>
        </div>
      )}

    </div>
  );
}
