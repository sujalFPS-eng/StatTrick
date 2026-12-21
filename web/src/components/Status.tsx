export function Loading({ what = "Loading" }: { what?: string }) {
  return <div className="state" role="status">{what}…</div>;
}

export function ErrorBox({ error }: { error: string }) {
  return (
    <div className="notice" role="alert">
      Couldn't load this: {error}. The data server may be waking up; try again in a few seconds.
    </div>
  );
}
