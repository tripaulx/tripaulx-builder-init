"""A public HTML page for the website tests (Markdown, llms-full, gate)."""

from django.http import HttpRequest, HttpResponse

PAGE = """<!doctype html>
<html lang="en">
<head>
  <title>About Acme</title>
  <link rel="canonical" href="https://acme.example.com/about/">
</head>
<body>
  <header><nav><a href="/">Home</a></nav></header>
  <main>
    <h1>About Acme</h1>
    <p>We sell <strong>houses</strong> by the sea.
       <a href="/contact/">Talk to us</a>.</p>
    <ul><li>Open on Saturdays</li></ul>
    <script>window.secret = 1;</script>
    <div id="cookie-banner">We use cookies.</div>
    <div data-agent-skip>Repeated frame</div>
    <p><a href="/x"><img src="/i.png" alt=""></a></p>
    {extra}
  </main>
  <footer>Footer links</footer>
</body>
</html>
"""


def about(request: HttpRequest) -> HttpResponse:
    """Return the sample page; ``agent_markdown`` shows in the body."""
    flag = "full" if getattr(request, "agent_markdown", False) else "lazy"
    return HttpResponse(PAGE.replace("{extra}", f"<p>Render: {flag}</p>"))
