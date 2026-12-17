export interface SearchConfig {
  market: string
  anchor_min_price: number
  anchor_min_year_built: number
  anchor_min_count: number
  anchor_price_fallbacks: number[]
  merge_shared_site_anchors: boolean
  exclude_highrise_condo_anchors: boolean
  cluster_radius_miles: number
  cluster_min_members: number
  allow_singleton_clusters: boolean
  adjacent_radius_feet: number
  candidate_max_value: number | null
  candidate_max_year_built: number
  min_plausible_value: number | null
  exclude_corporate_owners: boolean
  include_trusts: boolean
  weight_price_spread: number
  weight_lot_size: number
  weight_age: number
  weight_proximity: number
  weight_hold_length: number
  weight_absentee: number
  lot_size_full_credit_sqft: number
  age_credit_starts_years: number
  age_full_credit_years: number
  long_hold_years: number
  penalty_recent_entity_buyer: number
  recent_entity_buyer_years: number
  penalty_pending_sale: number
  penalty_bad_value: number
  builder_offers: boolean
  lot_sales_since: string
  lot_sales_min_per_zip: number
  pitch_margin: number
  close_margin: number
  max_candidates_per_cluster: number
  max_data_age_days: number
}

export interface Provenance {
  source: string
  source_url: string | null
  retrieved_at: string
}

export interface AnchorHome {
  id: string
  address: string
  city: string
  state: string
  zip_code: string
  lat: number
  lon: number
  price: number
  status: 'listed' | 'under_contract' | 'sold' | 'failed' | 'off_market'
  year_built: number
  builder: string | null
  parcel_id: string | null
  listing_url: string | null
  property_type: string | null
  building_sqft: number | null
  lot_size_sqft: number | null
  estimated_value: number | null
  last_sale_price: number | null
  last_sale_date: string | null
  list_price: number | null
  site_label: string | null
  site_unit_count: number
  group: string | null
  group_basis: string | null
  provenance: Provenance
}

export interface Parcel {
  parcel_id: string
  address: string
  city: string
  state: string
  zip_code: string
  lat: number
  lon: number
  year_built: number | null
  lot_size_sqft: number | null
  estimated_value: number | null
  owner_name: string | null
  assessor_url: string | null
  zillow_url: string | null
  building_sqft: number | null
  last_sale_price: number | null
  last_sale_date: string | null
  equity: number | null
  loan_balance: number | null
  owner_occupied: boolean | null
  mls_status: string | null
  provenance: Provenance
}

export interface BuilderOffer {
  likely: number
  low: number
  high: number
  gap_to_value: number
  verdict: 'pitch' | 'close' | 'above'
  lot_comp_price: number
  residual_low: number
  residual_high: number
  finished_price: number
  comps_used: number
  comps_scope: string
}

export interface OwnershipClassification {
  owner_name: string
  ownership_type: 'individual' | 'trust' | 'corporate' | 'government' | 'unknown'
  confidence: number
  matched_rule: string
  needs_review: boolean
}

export interface Candidate {
  parcel: Parcel
  ownership: OwnershipClassification
  nearest_anchor_id: string
  distance_to_anchor_ft: number
  nearby_anchors: [string, number][]
  anchor_top_price: number
  value_used: number | null
  value_source: 'estimate' | 'last_sale' | 'none'
  value_gap: number
  years_owned: number | null
  group: string
  group_basis: string
  flags: string[]
  score: number
  score_breakdown: Record<string, number>
  builder_offer: BuilderOffer | null
}

export interface Cluster {
  id: string
  anchor_ids: string[]
  anchors: AnchorHome[]
  centroid_lat: number
  centroid_lon: number
  bbox: [number, number, number, number]
  avg_anchor_price: number
  is_singleton: boolean
  candidates: Candidate[]
}

export interface RunSummary {
  market: string
  generated_at: string
  config: SearchConfig
  anchors_found: number
  clusters_found: number
  parcels_scanned: number
  candidates_returned: number
  stale_sources: string[]
  review_queue: OwnershipClassification[]
  anchor_min_price_used: number
  anchors_excluded: string[]
  lot_sales_used: number
  notes: string[]
}

export interface RunResult {
  summary: RunSummary
  clusters: Cluster[]
}

export interface OwnerContact {
  parcel_id: string | null
  owner_name: string | null
  phones: string[]
  emails: string[]
}

export interface Market {
  id: string
  label: string
}
