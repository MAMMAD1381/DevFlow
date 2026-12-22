interface VerificationBadgeProps {
  verified: boolean
}

export default function VerificationBadge({ verified }: VerificationBadgeProps) {
  if (verified) {
    return (
      <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
        Verified
      </span>
    )
  }

  return (
    <span className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
      Unverified
    </span>
  )
}
