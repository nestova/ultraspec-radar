import { useState } from 'react'

import { skipTrace } from '../api'
import type { Candidate, Cluster, OwnerContact } from '../types'
import { formatCurrency, formatFeet, formatNumber } from '../format'

interface Props {
  cluster: Cluster | null
  group: string
}

const VERDICT: Record<string, { label: string; className: string }> = {
  pitch: { label: 'pitch', className: 'tag-pitch' },
  close: { label: 'close', className: 'tag-trust' },
  above: { label: 'value above', className: 'tag-review' },
}

function breakdownTitle(candidate: Candidate): string {
  return Object.entries(candidate.score_breakdown)
    .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value > 0 ? '+' : ''}${value}`)
    .join('\n')
}

function offerTitle(candidate: Candidate): string {
  const offer = candidate.builder_offer
  if (!offer) return ''
  return [
    `Range ${formatCurrency(offer.low)} to ${formatCurrency(offer.high)}`,
    `Lot comps: ${formatCurrency(offer.lot_comp_price)}`,
    `Residual: ${formatCurrency(offer.residual_low)} to ${formatCurrency(offer.residual_high)}`,
    `New builds nearby (median): ${formatCurrency(offer.finished_price)}`,
    `${offer.comps_used} lot purchases (${offer.comps_scope})`,
  ].join('\n')
}

export function CandidateTable({ cluster, group }: Props) {
  const [contacts, setContacts] = useState<Record<string, OwnerContact>>({})
  const [tracing, setTracing] = useState<Set<string>>(new Set())
  const [errors, setErrors] = useState<Record<string, string>>({})

  const handleSkipTrace = async (candidate: Candidate) => {
    const parcelId = candidate.parcel.parcel_id
    setTracing((prev) => new Set(prev).add(parcelId))
    setErrors((prev) => {
      const next = { ...prev }
      delete next[parcelId]
      return next
    })
    try {
      const contact = await skipTrace(
        parcelId,
        candidate.parcel.address,
        candidate.parcel.city,
        candidate.parcel.state,
        candidate.parcel.zip_code,
      )
      setContacts((prev) => ({ ...prev, [parcelId]: contact }))
    } catch (err) {
      setErrors((prev) => ({ ...prev, [parcelId]: (err as Error).message }))
    } finally {
      setTracing((prev) => {
        const next = new Set(prev)
        next.delete(parcelId)
        return next
      })
    }
  }

  if (!cluster) {
    return (
      <div className="empty">
        <h3>No cluster selected</h3>
        <p>Pick a cluster to see its ranked teardown candidates.</p>
      </div>
    )
  }

  const candidates = cluster.candidates.filter((candidate) => !group || candidate.group === group)

  if (candidates.length === 0) {
    return (
      <div className="empty">
        <h3>No candidates survived the filters</h3>
        <p>
          Every nearby parcel was too new, too expensive, or corporate-owned. Loosen the value ceiling, move
          the age cutoff, or widen the search radius.
        </p>
      </div>
    )
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Address</th>
            <th scope="col">Score</th>
            <th scope="col">Group</th>
            <th scope="col">Owner</th>
            <th scope="col">Built</th>
            <th scope="col">Lot (sqft)</th>
            <th scope="col">Value</th>
            <th scope="col">Spread</th>
            <th scope="col">To anchor</th>
            <th scope="col">Owned</th>
            <th scope="col">Builder price</th>
            <th scope="col">Flags</th>
            <th scope="col">Owner contact</th>
          </tr>
        </thead>
        <tbody>
          {candidates.map((candidate, index) => {
            const offer = candidate.builder_offer
            const verdict = offer ? VERDICT[offer.verdict] : null
            const parcelId = candidate.parcel.parcel_id
            const contact = contacts[parcelId]
            const isTracing = tracing.has(parcelId)
            const error = errors[parcelId]
            return (
              <tr key={candidate.parcel.parcel_id}>
                <td className="rank">{index + 1}</td>
                <td>
                  {candidate.parcel.address}
                  {candidate.parcel.assessor_url && (
                    <>
                      {' '}
                      <a href={candidate.parcel.assessor_url} target="_blank" rel="noreferrer">
                        assessor
                      </a>
                    </>
                  )}
                </td>
                <td className="mono" title={breakdownTitle(candidate)}>
                  <strong>{candidate.score.toFixed(1)}</strong>
                </td>
                <td title={candidate.group_basis}>
                  <span className="tag">{candidate.group}</span>{' '}
                  <small>{candidate.group_basis.split(':')[0]}</small>
                </td>
                <td>
                  {candidate.parcel.owner_name}
                  <br />
                  <span className={`tag ${candidate.ownership.ownership_type === 'trust' ? 'tag-trust' : ''}`}>
                    {candidate.ownership.ownership_type}
                  </span>
                  {candidate.parcel.owner_occupied === false && <span className="tag">absentee</span>}
                  {candidate.ownership.needs_review && <span className="tag tag-review">review</span>}
                </td>
                <td className="mono">{candidate.parcel.year_built}</td>
                <td className="mono">{formatNumber(candidate.parcel.lot_size_sqft)}</td>
                <td className="mono">
                  {formatCurrency(candidate.value_used)}
                  {candidate.value_source === 'last_sale' && (
                    <>
                      <br />
                      <small>last sale</small>
                    </>
                  )}
                </td>
                <td className="mono">{formatCurrency(candidate.value_gap)}</td>
                <td className="mono">{formatFeet(candidate.distance_to_anchor_ft)}</td>
                <td className="mono">
                  {candidate.years_owned == null ? 'no sale' : `${candidate.years_owned.toFixed(0)} yrs`}
                </td>
                <td className="mono" title={offerTitle(candidate)}>
                  {offer ? formatCurrency(offer.likely) : '—'}
                  {verdict && (
                    <>
                      <br />
                      <span className={`tag ${verdict.className}`}>{verdict.label}</span>
                    </>
                  )}
                </td>
                <td className="flags">
                  <small>{candidate.flags.join('; ')}</small>
                </td>
                <td className="mono">
                  {contact ? (
                    <small>
                      {contact.phones.join(', ') || 'no phone'}
                      <br />
                      {contact.emails.join(', ') || 'no email'}
                    </small>
                  ) : (
                    <button
                      type="button"
                      className="skip-trace-btn"
                      disabled={isTracing}
                      onClick={() => void handleSkipTrace(candidate)}
                    >
                      {isTracing ? 'Tracing…' : error ? 'Retry' : 'Skip trace'}
                    </button>
                  )}
                  {error && <span className="skip-trace-error">{error}</span>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
