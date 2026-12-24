# Building a demo

A demo is a small web page built for one company: styled in that company's look, naming one problem it likely has, with a small working tool that fixes it. It shows a busy hiring manager what the user can do, which a resume can only claim. It also gives outreach something worth clicking.

Demos take real effort, so build them only for roles the user cares most about. Two a week at most.

## When a demo is worth it

Build one only when all of these hold:

- The user picked this role and has applied or is about to.
- Someone who will actually see the application can be reached: the founder at a small company, the head of that team, or the recruiter or hiring manager for that role. A firm-wide executive or someone on another team doesn't count.
- There's a verified way to reach them (see "Finding an email address" in `references/outreach.md`).

If nobody close to the hire can be reached, skip the demo and say why. The bottleneck research below still helps outreach and interviews.

## 1. Find the bottleneck

Start from the research brief (section H): 2-3 problems the company likely has, each with evidence you saw: its other open postings, product, customer reviews or news. "They're hiring four support reps and reviews complain about slow replies" is evidence. "Companies like this struggle with efficiency" isn't. Say "likely", since an outsider can't know.

## 2. Propose ideas

Turn them into 2-3 ideas. For each: one sentence on what it does, the bottleneck it fixes, and what the first screen shows. Recommend one and say why. Prefer an idea that uses a skill the role asks for. The user picks.

## 3. Research the look

From the company's own site, note its 2-4 main colors (real hex values), its type style, and how it uses photos. Record where each image came from. The page should feel like their world. It must also be plain that the user made it: put "Built by [name]" on the page, and never present it as an official company page.

## 4. Build the first screen, then stop

**The one-look test:** someone seeing the first screen for the first time knows what the tool does, who it's for and when they'd use it. A slogan fails this. "Smarter sourcing starts here" says nothing; "Type a product. Get ranked suppliers and a first email." passes.

Show the user a screenshot of the first screen with one plain sentence on what the tool does. If that sentence says something the screen doesn't, fix the screen. Get their yes before building the rest.

## 5. Build the page

In this order:

1. **First screen** in the company's colors and type.
2. **The problem,** one short beat in their terms, with the evidence.
3. **The working tool.** One simple tool that visibly fixes that one problem. It runs entirely in the page: scripted, no live AI calls, no backend, no accounts. Use realistic made-up sample data and label it as sample data. Never use real customer data.
4. **The close:** what the user built, their name, and one soft invitation, such as "Would love to talk for 15 minutes." No pay talk, no "I'm just a student".

Keep copy to one heading and one short line per section. Pictures before words. Every feature needs an obvious use to the reader, or cut it. Everything the page says about the user comes from `facts.md`.

If the platform has a web design skill, use it. Ask before spending paid credits on generated images or video.

## 6. Check it

- Look at it at laptop size (1440x900) and phone size (390x844). Many people open the link on a phone.
- Click through the tool as a stranger would.
- Check every claim about the company against its source.
- The user clicks through it and says it's ready.

## 7. Put it online

Publishing is public, so get the user's clear yes first. Any static host works: their own site, or a free one such as Netlify, Vercel, Cloudflare Pages or GitHub Pages. The user makes the account.

- Give it a short address with the company's name.
- Keep it out of search results: add `<meta name="robots" content="noindex">` to every page and leave it out of any sitemap. Anyone with the link can still open it.
- Open the live link and check that it loads, images included, before it goes in any message.

Save the source in `demos/<company>/` and log the demo in the tracker with its link and date.

## 8. Send it

The link goes in the email to the person close to the hire, after the user has applied and ideally within 2 days. See `references/outreach.md`. Mention the demo only to people it was built for.

## On ChatGPT or without a way to run code

Write the page as one self-contained HTML file the user downloads, opens in a browser and uploads to a static host.
