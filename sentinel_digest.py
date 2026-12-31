"""Read-only owner digest of a completed, current, locally verified receipt."""
import datetime
import hashlib
import hmac
import json
import unicodedata

class DigestUnavailable(ValueError):
    pass

def clean_text(value):
    if not isinstance(value, str):
        raise DigestUnavailable("invalid receipt title")
    return " ".join("".join(" " if unicodedata.category(ch).startswith("C") else ch for ch in value).split())[:500]

def build_digest(status, allowed):
    if status.get("repo") not in allowed or status.get("state") != "complete":
        raise DigestUnavailable("completed authorized mission required")
    receipt = status.get("receipt")
    if not isinstance(receipt, dict) or set(receipt) != {"payload","sha256"}:
        raise DigestUnavailable("receipt unavailable")
    payload=receipt["payload"]
    encoded=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()
    if not isinstance(receipt["sha256"],str) or not hmac.compare_digest(hashlib.sha256(encoded).hexdigest(),receipt["sha256"]):
        raise DigestUnavailable("receipt integrity unavailable")
    if not isinstance(payload,dict) or set(payload)!={"mission","epoch","repo","mode","evidence"}:
        raise DigestUnavailable("receipt binding unavailable")
    if any(payload[p]!=status[s] for p,s in (("mission","id"),("epoch","epoch"),("repo","repo"),("mode","mode"))):
        raise DigestUnavailable("receipt binding unavailable")
    modes={"issues":["issues"],"pulls":["pulls"],"both":["issues","pulls"]}
    if payload["mode"] not in modes or not isinstance(payload["evidence"],list):
        raise DigestUnavailable("receipt scope unavailable")
    if [part.get("kind") if isinstance(part,dict) else None for part in payload["evidence"]]!=modes[payload["mode"]]:
        raise DigestUnavailable("receipt coverage unavailable")
    lines=["Sprite Sentinel — Morning digest","Repository: "+payload["repo"],"Scope: "+payload["mode"],"Local receipt integrity verified; not a platform attestation.",
           "Completed observation only; not a live inventory or a verified public share."]
    for part in payload["evidence"]:
        if part.get("source") not in ("local HTTP fixture","Sprites GitHub connector") or part.get("window")!="first 100 open rows; not an exhaustive count":
            raise DigestUnavailable("receipt provenance unavailable")
        observed=part.get("observed_at")
        if not isinstance(observed,int) or isinstance(observed,bool) or not 0<observed<253402300799:
            raise DigestUnavailable("receipt time unavailable")
        stamp=datetime.datetime.fromtimestamp(observed,datetime.timezone.utc).isoformat()
        items=part.get("items")
        if not isinstance(items,list) or len(items)>100:
            raise DigestUnavailable("receipt rows unavailable")
        kind="Pull requests" if part["kind"]=="pulls" else "Issues"
        lines.extend(["",f"{kind}: {len(items)} observed",f"Source: {part['source']} · observed {stamp}","Coverage: first 100 open rows; not an exhaustive count"])
        seen=set()
        for row in items:
            if not isinstance(row,dict):
                raise DigestUnavailable("receipt row unavailable")
            n=row.get("number")
            days=row.get("days_since_update")
            if not isinstance(n,int) or isinstance(n,bool) or n<=0 or n in seen or not isinstance(days,int) or isinstance(days,bool) or days<0:
                raise DigestUnavailable("receipt row unavailable")
            seen.add(n)
            url=f"https://github.com/{payload['repo']}/{'pull' if part['kind']=='pulls' else 'issues'}/{n}"
            if row.get("url")!=url:
                raise DigestUnavailable("receipt row link unavailable")
            lines.append(f"- #{n} {clean_text(row.get('title'))} ({days}d since update at observation)")
            lines.append("  "+url)
        if not items:
            lines.append("No rows observed in this window.")
    return {"mode":payload["mode"],"text":"\n".join(lines),"sha256":receipt["sha256"],
            "sharing":"owner-reviewed copy only","platformAttestation":False}
