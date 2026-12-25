import { Component, type ReactNode } from "react";

/** When a page can't be shown, say so and leave the menu working; without this React empties the whole site.
 *  Mostly a page's file that didn't download (main.tsx has already tried again by itself). Going elsewhere clears it. */
export default class PageGuard extends Component<{ /** The address on screen. */ at: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.error(e); }
  componentDidUpdate(before: { at: string }) { if (this.state.failed && before.at !== this.props.at) this.setState({ failed: false }); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <section className="card" role="alert">
        <h1 style={{ fontSize: 27 }}>This page didn't load</h1>
        <p style={{ margin: 0 }}>Your connection may have dropped for a moment. Try again, or pick another page from the menu.</p>
        {/* a fresh start: the browser and React both remember a file that failed */}
        <button type="button" className="btn" style={{ alignSelf: "flex-start" }} onClick={() => window.location.reload()}>Try again</button>
      </section>
    );
  }
}
