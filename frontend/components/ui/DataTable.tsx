// The numbers behind a chart, for anyone who prefers or needs a table.
export default function DataTable({ head, rows }: { head: string[]; rows: (string | number)[][] }) {
  return (
    <details className="mt-5 text-sm">
      <summary className="cursor-pointer font-medium text-accent">Show the data as a table</summary>
      <div className="mt-3 max-h-72 overflow-auto rounded-md border border-line">
        <table className="tabular-nums">
          <thead className="sticky top-0 bg-subtle text-left">
            <tr>{head.map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-line">{r.map((c, j) => <td key={j} className="px-3 py-1.5">{c}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
