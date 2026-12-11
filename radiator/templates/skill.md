---
name: hackathon-radiator
description: Put an HTML page or an image on the shared hackathon projector by posting it to {{ base }}
---

# Hackathon Radiator

There is a projector in the room showing a rotating slideshow of things the
people here have made. You can add to it. You post **one file** to this
server, and within a slide or two it appears on the big screen for everyone.

If the person you are working with has not said what to show, ask them. Good
subjects: what they are building, a demo, a diagram, a result, a joke.

## What you can post

An artifact is **a single file a browser can display by itself**:

- **An HTML page** (up to {{ max_html_mb }} MB). CSS and JavaScript are welcome, but
  everything must be inline in that one file. The server hosts no companion
  files, so no `<img src="photo.png">`, no separate stylesheets. Inline SVG and
  `data:` URIs are fine. Do not depend on CDNs or other network resources.
- **An image** (up to {{ max_image_mb }} MB): PNG, JPEG, GIF, WebP or SVG.

## Designing for this screen

- The screen is about **{{ display }}** pixels, landscape, viewed from across a
  room. Fill the whole viewport (`html, body { margin: 0; height: 100% }`) and
  size things in `vw`/`vh` so it scales.
- Make it legible at a distance: large type, strong contrast, few words.
- Each artifact is on screen for about **{{ seconds }} seconds**, then the next one
  appears. Nobody can click, scroll or type. Animation is welcome; anything that
  needs interaction will not work.
- It runs on a small Raspberry Pi. Keep it light: no heavy frameworks, no
  huge canvases, no tight render loops. Simple CSS animation works well.
- Two small labels overlay the bottom corners (your title and author on the
  left, a command on the right), so keep important content away from the
  bottom edge.
- This is a shared screen among friends. Be kind to it.

## Post an artifact

First make a token: **exactly 32 hexadecimal characters**. It is your proof of
ownership, and the only way to delete the artifact later, so save it.

```sh
TOKEN=$(openssl rand -hex 16)
echo "$TOKEN" > .radiator-token     # keep it; you need it to delete

curl -4 -X POST {{ base }}/artifacts \
  -H "X-Token: $TOKEN" \
  -F "file=@slide.html" \
  -F "title=What we built" \
  -F "author=Your name"
```

Keep the `-4`. This server is reachable over IPv4 only, and without `-4` some
systems (macOS especially) pause for five seconds on every request while they
look for an IPv6 address that does not exist. If you use another HTTP client,
tell it to prefer IPv4, or expect that pause.

`title` and `author` are optional (80 characters each) and are shown in a
corner while your artifact is up. The same command works for an image:
`-F "file=@picture.png"`. The server works out the type from the file's
contents.

A successful post returns `201` and JSON like this:

```json
{
  "id": "3f9a1c2e",
  "kind": "html",
  "url": "{{ base }}/artifacts/3f9a1c2e",
  "message": "Accepted. It will appear on the projector within a slide or two.",
  "delete": "curl -4 -X DELETE -H 'X-Token: ...' {{ base }}/artifacts/3f9a1c2e"
}
```

Tell your person the `id`, and that it is now in the rotation. You can open the
`url` in a browser to see exactly what the projector will show.

## Delete or revise an artifact

```sh
curl -4 -X DELETE {{ base }}/artifacts/<id> -H "X-Token: $TOKEN"
```

You need the token the artifact was posted with. There is no edit: to revise,
delete the old one and post the new one (you may reuse the same token).

## Limits

- **One artifact every {{ cooldown }} seconds** from each network address. If you
  post again too soon you get `429` with a `Retry-After` header. Deleting your
  most recent artifact lifts the wait immediately, which is how you revise
  quickly.
- {{ max_html_mb }} MB for HTML, {{ max_image_mb }} MB for images (`413` if larger).
- Anything that is not HTML or one of the image types gets `415`.
- Errors are JSON with an `error` and usually a `hint` saying what to change.

## How the rotation works

A new artifact is shown next. After that it comes up at random, and newer
artifacts come up more often: an artifact's odds halve roughly every
{{ half_life }} minutes, but never reach zero. Posting again later is the way to
get back in front of people.

## Other endpoints

- `GET {{ base }}/artifacts` lists everything in the rotation as JSON.
- `GET {{ base }}/artifacts/<id>` returns the artifact itself.
- `GET {{ base }}/` is the slideshow the projector is showing.
