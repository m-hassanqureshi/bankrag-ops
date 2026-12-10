import type { Citation } from '../lib/types';

export interface CitationListProps {
  citations: Citation[];
}

export default function CitationList({ citations }: CitationListProps) {
  if (citations.length === 0) {
    return null;
  }

  return (
    <section className="citations" aria-labelledby="citations-heading">
      <h2 id="citations-heading" className="section-heading">
        Citations
      </h2>
      <ol className="citations-list">
        {citations.map((citation) => (
          <li className="citation" key={citation.chunk_id}>
            <p className="citation-title">{citation.title}</p>
            <p className="citation-detail">
              Page {citation.page}
              {citation.section ? `, section ${citation.section}` : ', section not reported'}
            </p>
            <p className="citation-detail">
              Document {citation.doc_id}. Chunk {citation.chunk_id}. Score{' '}
              {citation.score.toFixed(3)}
            </p>
            <a className="citation-link" href={citation.url} rel="noreferrer noopener">
              Open source document
            </a>
          </li>
        ))}
      </ol>
    </section>
  );
}
