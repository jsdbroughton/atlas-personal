---
name: hubspot-meeting-transcript
description: >-
  Read the words said in a HubSpot Notetaker meeting (Google Meet, Teams, or
  Zoom). Use when the meeting summary is not enough and the caller needs the
  utterances, a speaker turn, or a quote. The meeting is CRM object type
  0-47. A call recording is a different object and is not this skill.
---

# HubSpot meeting transcript

The words are on HubSpot's recording review call. CRM properties hold the summary and `hs_meeting_transcription_id`. The id this call uses is the meeting's `hs_object_id`.

Portal `147435436`. The fetch runs on a page whose origin is `https://app-eu1.hubspot.com`.

## 1. Meeting id

Use `explore-hubspot` to find the meeting. Keep `hs_object_id` and `hs_has_meeting_transcript`.

Done when the object id is in hand. When `hs_has_meeting_transcript` is false, stop: that meeting has no recording. Report the title and that reason.

`crmObjectId` is `hs_object_id`. Leave `hs_meeting_transcription_id` on the record.

## 2. Signed-in page

Open `https://app-eu1.hubspot.com` in the harness browser, or reuse a tab already on that host. Read the page.

Done when the page is the HubSpot app. A login or expired-session page ends the run: say the browser needs one sign-in on that host. Do not type credentials.

## 3. Fetch

In that page, one script. Read `hubspotapi-csrf` from `document.cookie` and send it on the request. The cookie value stays inside the script: it is not part of the return value, a file, or the reply.

```javascript
const csrf = decodeURIComponent(
  document.cookie.split('; ').find((c) => c.startsWith('hubspotapi-csrf='))
    ?.split('=').slice(1).join('=') ?? ''
)
const meetingId = /* hs_object_id, a number */
const resp = await fetch(
  'https://app-eu1.hubspot.com/api/chirp-frontend-app/v1/gateway/com.hubspot.recording.review.be.rpc.InitializationRpc/getRecordingReviewResponse?portalId=147435436',
  {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-HubSpot-CSRF-hubspotapi': csrf
    },
    body: JSON.stringify({ crmObjectId: meetingId, objectTypeId: '0-47' })
  }
)
const json = await resp.json()
const transcript = json?.data?.result?.transcript
const participants = json?.data?.result?.callMetadata?.callParticipantsMetadata ?? []
return {
  status: resp.status,
  transcriptionStatus: transcript?.transcriptionStatus ?? null,
  durationMs: json?.data?.result?.mediaInfo?.duration ?? null,
  participants: participants.map((p) => ({
    track: p.mappedSpeakerTrackId ?? null,
    name: p.participantName ?? null,
    type: p.participantType ?? null,
    domain: (p.participantEmail ?? '').split('@')[1] || null
  })),
  utterances: (transcript?.utterances ?? []).map((u) => ({
    track: u.speakerTrackId,
    start: u.startTimeSeconds,
    end: u.endTimeSeconds,
    text: u.utterance
  }))
}
```

Done when that object is back. A non-200, or a body with no `data.result`, means the recording is gone. Report the status and this review URL, then move on:

`https://app-eu1.hubspot.com/schedule-workspace/147435436/review/0-47/<meetingId>`

## 4. Speakers

A participant with `mappedSpeakerTrackId` set owns that track. A participant with no track stays unmapped; those turns keep their track number.

A `participantType` of `USER` on the `speckle.systems` domain is Speckle. Label the turn with that side. The address stays out of the reply.

## 5. Trailing gap

`transcriptionStatus: COMPLETED` means the transcript job finished. It does not mean the recording was covered.

A trailing gap is a last turn whose `end` is more than 60 seconds before `durationMs / 1000`. A quiet ending inside that minute is a complete recording.

On a trailing gap, read the last turns. When they dismiss the Notetaker, say the recording ends there because the Notetaker left, and give both times. Otherwise say the transcript cuts off at that second on a recording of that length, and use the turns you have.

## 6. Hand-back

Each turn you surface has a side, a timestamp, and the words. Company-level, unless the user asked for a named person. The review URL goes with the meeting.

Checked in September 2026 for Notetaker meetings on Google Meet, Teams, and Zoom. The same call for each. `hs_static_app_version` is unused.
