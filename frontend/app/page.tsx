import QueryForm from '../components/QueryForm';

export default function Page() {
  return (
    <main id="main" className="page">
      <header className="page-header">
        <h1>Bank policy answers</h1>
        <p className="lede">
          Answers come from the indexed policy documents only. The service abstains when the
          documents do not support an answer.
        </p>
      </header>
      <QueryForm />
      <footer className="page-footer">
        <p>
          Responses are rendered exactly as the gateway returned them. Nothing is generated in the
          browser.
        </p>
      </footer>
    </main>
  );
}
