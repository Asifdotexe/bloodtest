use std::cmp::Reverse;
use std::collections::HashMap;
use std::env;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::process;

fn skip_ws(bytes: &[u8], mut i: usize) -> usize {
    while i < bytes.len() && matches!(bytes[i], b' ' | b'\t' | b'\r' | b'\n') {
        i += 1;
    }
    i
}

fn parse_json_string(bytes: &[u8], start: usize) -> Option<(String, usize)> {
    if bytes.get(start) != Some(&b'"') {
        return None;
    }
    let mut i = start + 1;
    let mut out = String::new();
    let mut chunk_start = i;
    while i < bytes.len() {
        match bytes[i] {
            b'"' => {
                out.push_str(std::str::from_utf8(&bytes[chunk_start..i]).ok()?);
                return Some((out, i + 1));
            }
            b'\\' => {
                out.push_str(std::str::from_utf8(&bytes[chunk_start..i]).ok()?);
                i += 1;
                let esc = *bytes.get(i)?;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\x08'),
                    b'f' => out.push('\x0c'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let hex = std::str::from_utf8(bytes.get(i + 1..i + 5)?).ok()?;
                        let code = u32::from_str_radix(hex, 16).ok()?;
                        let ch = char::from_u32(code)?;
                        out.push(ch);
                        i += 4;
                    }
                    _ => return None,
                }
                i += 1;
                chunk_start = i;
            }
            _ => i += 1,
        }
    }
    None
}

fn skip_json_value(bytes: &[u8], start: usize) -> Option<usize> {
    let i = skip_ws(bytes, start);
    let b = *bytes.get(i)?;
    match b {
        b'"' => {
            let mut j = i + 1;
            while j < bytes.len() {
                match bytes[j] {
                    b'"' => return Some(j + 1),
                    b'\\' => j += 2,
                    _ => j += 1,
                }
            }
            None
        }
        b'{' | b'[' => {
            let mut depth = 0usize;
            let mut j = i;
            let mut in_str = false;
            while j < bytes.len() {
                if in_str {
                    if bytes[j] == b'\\' {
                        j += 2;
                        continue;
                    }
                    if bytes[j] == b'"' {
                        in_str = false;
                    }
                } else {
                    match bytes[j] {
                        b'"' => in_str = true,
                        b'{' | b'[' => depth += 1,
                        b'}' | b']' => {
                            depth -= 1;
                            if depth == 0 {
                                return Some(j + 1);
                            }
                        }
                        _ => {}
                    }
                }
                j += 1;
            }
            None
        }
        _ => {
            let mut j = i;
            while j < bytes.len() && !matches!(bytes[j], b',' | b'}' | b']' | b' ' | b'\t' | b'\r' | b'\n') {
                j += 1;
            }
            Some(j)
        }
    }
}

fn parse_status_endpoint(line: &[u8]) -> Option<(i64, String)> {
    let mut i = skip_ws(line, 0);
    if *line.get(i)? != b'{' {
        return None;
    }
    i += 1;
    let mut status: Option<i64> = None;
    let mut endpoint: Option<String> = None;

    loop {
        i = skip_ws(line, i);
        if *line.get(i)? == b'}' {
            break;
        }
        let (key, next_i) = parse_json_string(line, i)?;
        i = skip_ws(line, next_i);
        if *line.get(i)? != b':' {
            return None;
        }
        i = skip_ws(line, i + 1);

        if key == "status" {
            let end = skip_json_value(line, i)?;
            let raw = std::str::from_utf8(&line[i..end]).ok()?.trim();
            status = raw.parse::<i64>().ok();
            i = end;
        } else if key == "endpoint" {
            let (val, end) = parse_json_string(line, i)?;
            endpoint = Some(val);
            i = end;
        } else {
            i = skip_json_value(line, i)?;
        }

        i = skip_ws(line, i);
        match *line.get(i)? {
            b',' => i += 1,
            b'}' => break,
            _ => return None,
        }
    }
    Some((status?, endpoint?))
}

fn escape_json_str(s: &str, out: &mut String) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\x08' => out.push_str("\\b"),
            '\x0c' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

pub fn run_logagg(path: &str) -> Result<String, String> {
    let file = File::open(path).map_err(|e| format!("failed to open {path}: {e}"))?;
    let mut reader = BufReader::with_capacity(256 * 1024, file);
    let mut buf = Vec::with_capacity(512);
    let mut total_errors: u64 = 0;
    let mut counts: HashMap<String, u64> = HashMap::new();

    loop {
        buf.clear();
        let n = reader
            .read_until(b'\n', &mut buf)
            .map_err(|e| format!("read error: {e}"))?;
        if n == 0 {
            break;
        }
        let trimmed = buf
            .iter()
            .position(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'))
            .map(|start| {
                let end = buf
                    .iter()
                    .rposition(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'))
                    .map_or(start, |e| e + 1);
                &buf[start..end]
            })
            .unwrap_or(&[]);

        if trimmed.is_empty() {
            continue;
        }

        if let Some((status, endpoint)) = parse_status_endpoint(trimmed) {
            if status >= 400 {
                total_errors += 1;
                if let Some(c) = counts.get_mut(&endpoint) {
                    *c += 1;
                } else {
                    counts.insert(endpoint, 1);
                }
            }
        } else {
            return Err("invalid JSON log line".to_string());
        }
    }

    let mut items: Vec<(String, u64)> = counts.into_iter().collect();
    items.sort_by(|a, b| Reverse(a.1).cmp(&Reverse(b.1)).then_with(|| a.0.cmp(&b.0)));
    items.truncate(20);

    let mut out = String::with_capacity(1024);
    out.push_str(&format!("{{\"total_errors\":{total_errors},\"top_endpoints\":["));
    for (idx, (ep, cnt)) in items.iter().enumerate() {
        if idx > 0 {
            out.push(',');
        }
        out.push_str("{\"endpoint\":");
        escape_json_str(ep, &mut out);
        out.push_str(&format!(",\"count\":{cnt}}}"));
    }
    out.push_str("]}");
    Ok(out)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut input: Option<String> = None;
    let mut i = 1;
    while i < args.len() {
        if args[i] == "--input" && i + 1 < args.len() {
            input = Some(args[i + 1].clone());
            i += 2;
        } else {
            i += 1;
        }
    }
    let path = input.unwrap_or_else(|| {
        eprintln!("usage: logagg --input <path>");
        process::exit(2);
    });
    match run_logagg(&path) {
        Ok(json) => println!("{json}"),
        Err(e) => {
            eprintln!("{e}");
            process::exit(1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_status_endpoint_escaped() {
        let line = br#"{"ts":"x","endpoint":"/a\"b","status":404,"extra":{"nested":[1,2]}}"#;
        let (st, ep) = parse_status_endpoint(line).unwrap();
        assert_eq!(st, 404);
        assert_eq!(ep, r#"/a"b"#);
    }
}
