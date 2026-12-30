use std::env;
use std::fs::{self, File};
use std::io::{BufRead, BufReader};
use std::path::Path;
use std::process;

#[inline]
fn is_upper_alnum(b: u8) -> bool {
    matches!(b, b'0'..=b'9' | b'A'..=b'Z')
}

#[inline]
fn is_alnum(b: u8) -> bool {
    matches!(b, b'0'..=b'9' | b'A'..=b'Z' | b'a'..=b'z')
}

fn scan_line(bytes: &[u8], count_a: &mut u64, count_b: &mut u64, count_c: &mut u64) {
    let mut i = 0;
    let len = bytes.len();
    while i < len {
        if i + 20 <= len && &bytes[i..i + 4] == b"AKIA" && bytes[i + 4..i + 20].iter().all(|&b| is_upper_alnum(b)) {
            *count_a += 1;
            i += 20;
            continue;
        }
        if i + 32 <= len
            && &bytes[i..i + 8] == b"sk-live-"
            && bytes[i + 8..i + 32].iter().all(|&b| is_alnum(b))
        {
            *count_b += 1;
            i += 32;
            continue;
        }
        if i + 40 <= len && &bytes[i..i + 4] == b"ghp_" && bytes[i + 4..i + 40].iter().all(|&b| is_alnum(b)) {
            *count_c += 1;
            i += 40;
            continue;
        }
        i += 1;
    }
}

fn walk_dir(dir: &Path, files: &mut u64, a: &mut u64, b: &mut u64, c: &mut u64, buf: &mut Vec<u8>) -> Result<(), String> {
    let mut entries: Vec<_> = fs::read_dir(dir)
        .map_err(|e| format!("read_dir {}: {e}", dir.display()))?
        .filter_map(Result::ok)
        .collect();
    entries.sort_by_key(|e| e.file_name());

    for entry in entries {
        let path = entry.path();
        let ftype = entry.file_type().map_err(|e| format!("file_type: {e}"))?;
        if ftype.is_dir() {
            walk_dir(&path, files, a, b, c, buf)?;
        } else if ftype.is_file() && path.extension().and_then(|s| s.to_str()) == Some("md") {
            *files += 1;
            let file = File::open(&path).map_err(|e| format!("open {}: {e}", path.display()))?;
            let mut reader = BufReader::with_capacity(64 * 1024, file);
            loop {
                buf.clear();
                let n = reader.read_until(b'\n', buf).map_err(|e| format!("read: {e}"))?;
                if n == 0 {
                    break;
                }
                scan_line(buf, a, b, c);
            }
        }
    }
    Ok(())
}

pub fn run_textscan(root: &Path) -> Result<String, String> {
    let mut files = 0u64;
    let mut a = 0u64;
    let mut b = 0u64;
    let mut c = 0u64;
    let mut buf = Vec::with_capacity(4096);
    walk_dir(root, &mut files, &mut a, &mut b, &mut c, &mut buf)?;
    Ok(format!(
        "{{\"files_scanned\":{files},\"matches\":{{\"rule_a\":{a},\"rule_b\":{b},\"rule_c\":{c}}}}}"
    ))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let mut dir: Option<String> = None;
    let mut i = 1;
    while i < args.len() {
        if args[i] == "--dir" && i + 1 < args.len() {
            dir = Some(args[i + 1].clone());
            i += 2;
        } else {
            i += 1;
        }
    }
    let root = dir.unwrap_or_else(|| {
        eprintln!("usage: textscan --dir <path>");
        process::exit(2);
    });
    match run_textscan(Path::new(&root)) {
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
    fn test_scan_line() {
        let mut a = 0;
        let mut b = 0;
        let mut c = 0;
        scan_line(
            b"AKIA0123456789ABCDEF sk-live-abcdefghijklmnop12345678 ghp_0123456789abcdefghijklmnopqrstuvwxyz",
            &mut a,
            &mut b,
            &mut c,
        );
        assert_eq!((a, b, c), (1, 1, 1));
    }
}
