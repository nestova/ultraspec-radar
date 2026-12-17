import type { Market, SearchConfig } from '../types'

interface Props {
  config: SearchConfig
  markets: Market[]
  busy: boolean
  canExport: boolean
  onChange: (patch: Partial<SearchConfig>) => void
  onRun: () => void
  onExport: () => void
  onExportXlsx: () => void
  onReset: () => void
}

type NumericKey = {
  [K in keyof SearchConfig]: SearchConfig[K] extends number ? K : never
}[keyof SearchConfig]

type OptionalNumericKey = 'candidate_max_value' | 'min_plausible_value'

type BooleanKey = {
  [K in keyof SearchConfig]: SearchConfig[K] extends boolean ? K : never
}[keyof SearchConfig]

export function ControlRail({
  config,
  markets,
  busy,
  canExport,
  onChange,
  onRun,
  onExport,
  onExportXlsx,
  onReset,
}: Props) {
  const optionalNumberField = (key: OptionalNumericKey, label: string, placeholder: string, step = 1) => (
    <div className="field" key={key}>
      <label htmlFor={key}>{label}</label>
      <input
        id={key}
        type="number"
        step={step}
        placeholder={placeholder}
        value={config[key] ?? ''}
        onChange={(event) =>
          onChange({
            [key]: event.target.value === '' ? null : Number(event.target.value),
          } as Partial<SearchConfig>)
        }
      />
    </div>
  )

  const checkbox = (key: BooleanKey, label: string) => (
    <div className="field-inline" key={key}>
      <input
        id={key}
        type="checkbox"
        checked={config[key]}
        onChange={(event) => onChange({ [key]: event.target.checked } as Partial<SearchConfig>)}
      />
      <label htmlFor={key}>{label}</label>
    </div>
  )

  const numberField = (key: NumericKey, label: string, step = 1) => (
    <div className="field" key={key}>
      <label htmlFor={key}>{label}</label>
      <input
        id={key}
        type="number"
        step={step}
        value={config[key]}
        onChange={(event) => onChange({ [key]: Number(event.target.value) } as Partial<SearchConfig>)}
      />
    </div>
  )

  return (
    <aside className="rail">
      <section>
        <h2>Market</h2>
        <div className="field">
          <label htmlFor="market">Pilot market</label>
          <select
            id="market"
            value={config.market}
            onChange={(event) => onChange({ market: event.target.value })}
          >
            {markets.map((market) => (
              <option key={market.id} value={market.id}>
                {market.label}
              </option>
            ))}
          </select>
        </div>
      </section>

      <section>
        <h2>Anchor homes</h2>
        {numberField('anchor_min_price', 'Minimum price ($)', 250000)}
        {numberField('anchor_min_year_built', 'Built in or after')}
        {numberField('anchor_min_count', 'Lower the bar below this many anchors')}
        {checkbox('merge_shared_site_anchors', 'Merge townhome units on one site')}
        {checkbox('exclude_highrise_condo_anchors', 'Leave out high-rise condo units')}
      </section>

      <section>
        <h2>Clustering</h2>
        {numberField('cluster_radius_miles', 'Cluster radius (mi)', 0.05)}
        {numberField('cluster_min_members', 'Minimum anchors per cluster')}
        {checkbox('allow_singleton_clusters', 'Keep lone anchors as clusters')}
      </section>

      <section>
        <h2>Candidate filters</h2>
        {numberField('adjacent_radius_feet', 'Search radius (ft)', 50)}
        {optionalNumberField('candidate_max_value', 'Maximum value ($)', 'Below the anchor bar', 50000)}
        {numberField('candidate_max_year_built', 'Built in or before')}
        {optionalNumberField('min_plausible_value', 'Distrust estimates under ($)', 'Market default', 50000)}
        {checkbox('include_trusts', 'Include trust-owned parcels')}
        {checkbox('exclude_corporate_owners', 'Exclude LLC / corporate owners')}
      </section>

      <section>
        <h2>Teardown score (points)</h2>
        {numberField('weight_price_spread', 'Price spread vs anchor')}
        {numberField('weight_lot_size', 'Lot size')}
        {numberField('weight_age', 'Age past 40 years')}
        {numberField('weight_proximity', 'Distance to anchor')}
        {numberField('weight_hold_length', 'Years owned')}
        {numberField('weight_absentee', 'Absentee owner')}
        {numberField('penalty_recent_entity_buyer', 'Penalty: recent LLC/trust buyer')}
        {numberField('penalty_pending_sale', 'Penalty: pending sale')}
        {numberField('penalty_bad_value', 'Penalty: bad value data')}
      </section>

      <section>
        <h2>Output</h2>
        {checkbox('builder_offers', 'Estimate builder offers')}
        {numberField('max_candidates_per_cluster', 'Candidates per cluster')}
        {numberField('max_data_age_days', 'Freshness limit (days)')}
      </section>

      <div className="actions">
        <button className="btn btn-primary" onClick={onRun} disabled={busy}>
          {busy ? 'Scanning…' : 'Run scan'}
        </button>
        <button className="btn" onClick={onExportXlsx} disabled={busy || !canExport}>
          Export Excel
        </button>
        <button className="btn" onClick={onExport} disabled={busy || !canExport}>
          Export CSV
        </button>
        <button className="btn" onClick={onReset} disabled={busy}>
          Reset to defaults
        </button>
      </div>
    </aside>
  )
}
