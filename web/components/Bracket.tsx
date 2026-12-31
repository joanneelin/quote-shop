/** The sample bracket's top view, redrawn from fixtures/sample_bracket.pdf at 72 units per inch. */
export default function Bracket() {
  const holes = [[137, 195], [371, 195], [137, 285], [371, 285]];
  return (
    <svg className="bracket" viewBox="62 98 462 262" role="img" aria-label="Drawing of a mounting bracket, 4 by 2 inches, with holes and a pocket">
      <defs>
        <marker id="tip" viewBox="0 0 8 6" refX="8" refY="3" markerWidth="8" markerHeight="6" orient="auto-start-reverse">
          <path d="M0 0 8 3 0 6z" fill="currentColor" />
        </marker>
      </defs>
      <g fill="none" stroke="currentColor">
        <g strokeWidth="2.2">
          <rect x="110" y="168" width="288" height="144" rx="9" />
          <rect x="209" y="213" width="90" height="54" rx="9" />
          <circle cx="254" cy="240" r="18" />
          {holes.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="9.25" />)}
          {[182, 326].map((x) => <circle key={x} cx={x} cy="240" r="7.4" />)}
        </g>
        <g strokeWidth="1" opacity="0.75">
          {[182, 326].map((x) => <path key={x} d={`M${x} 230.5a9.5 9.5 0 1 1-9.5 9.5`} />)}
          {holes.map(([x, y]) => <path key={`${x}-${y}`} d={`M${x - 14} ${y}h28M${x} ${y - 14}v28`} strokeDasharray="9 3 4 3" />)}
          <path d="M230 240h48M254 216v48" strokeDasharray="16 4 8 4" />
          <path d="M110 162v-32M398 162v-32M104 168H72M104 312H72" />
        </g>
        <g strokeWidth="1.2">
          <path d="M110 136h288" markerStart="url(#tip)" markerEnd="url(#tip)" />
          <path d="M80 168v144" markerStart="url(#tip)" markerEnd="url(#tip)" />
          <path d="M436 128h-9L378 189" markerEnd="url(#tip)" />
          <path d="M436 270h-9L333 243" markerEnd="url(#tip)" />
          <path d="M306 340h-9L261 256" markerEnd="url(#tip)" />
        </g>
      </g>
      <g className="dims" fill="currentColor">
        <text x="254" y="128" textAnchor="middle">4.000</text>
        <text transform="translate(74 240) rotate(-90)" textAnchor="middle">2.000</text>
        <text x="440" y="132">4X Ø.257</text>
        <text x="440" y="274">2X 1/4-20</text>
        <text x="310" y="344">Ø.500 ±.001</text>
      </g>
    </svg>
  );
}
