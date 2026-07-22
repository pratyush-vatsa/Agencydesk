export default function Logo({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
      {/* Two overlapping rounded squares: the agency and the client, connected. */}
      <rect x="3" y="9" width="22" height="22" rx="6" fill="#1F6F6B" />
      <rect x="15" y="3" width="22" height="22" rx="6" fill="#B98B2A" fillOpacity="0.9" />
      <rect x="15" y="9" width="10" height="16" fill="#17524F" fillOpacity="0.55" />
    </svg>
  );
}
