import mingenceLogo from "../assets/mingence-logo.svg";

export function Logo({ onClick }: { onClick?: () => void }) {
  return (
    <button className="logo" onClick={onClick} aria-label="Mingence home">
      <img className="logo-image" src={mingenceLogo} alt="" />
      <span className="logo-word">MINGENCE</span>
    </button>
  );
}
