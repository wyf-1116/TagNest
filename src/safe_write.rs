//! Stage beside the destination so publication is a single filesystem rename.
use anyhow::{ensure, Context, Result};
use std::fs::{self, File};
use std::path::Path;
use std::sync::Mutex;

static WRITER: Mutex<()> = Mutex::new(());

pub fn replace(path: &Path, edit: impl FnOnce(&Path) -> Result<()>) -> Result<()> {
    let _guard = WRITER.lock().unwrap_or_else(|e| e.into_inner());
    let existing = match fs::symlink_metadata(path) {
        Ok(meta) => {
            ensure!(
                meta.is_file() && !meta.permissions().readonly(),
                "拒绝替换非普通文件或只读文件"
            );
            Some(meta)
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(e) => return Err(e.into()),
    };
    let nonce = rand::random::<u64>();
    let tmp = path.with_file_name(format!(".tagnest-{nonce:x}.tmp"));
    File::create_new(&tmp)?;
    let result = (|| {
        if existing.is_some() {
            fs::copy(path, &tmp)?;
        }
        edit(&tmp)?;
        File::open(&tmp)?.sync_all()?;
        if let Some(meta) = existing {
            let backup = path.with_file_name(format!(
                "{}.{}-{nonce:x}.bak",
                path.file_name().unwrap().to_string_lossy(),
                crate::util::now_secs()
            ));
            File::create_new(&backup)?;
            fs::copy(path, &backup).context("备份失败，已取消保存")?;
            File::open(&backup)?.sync_all()?;
            let current = fs::symlink_metadata(path)?;
            ensure!(
                current.is_file()
                    && current.len() == meta.len()
                    && current.modified()? == meta.modified()?,
                "文件已被其他程序修改，请重试"
            );
        } else {
            ensure!(!path.try_exists()?, "文件已存在");
        }
        fs::rename(&tmp, path)?;
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(tmp);
    }
    result.with_context(|| format!("保存失败 {}", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn failure_and_interrupted_batch() -> Result<()> {
        let dir = std::env::temp_dir().join(format!("tn-{}", rand::random::<u64>()));
        fs::create_dir(&dir)?;
        for name in ["a", "b", "c"] {
            fs::write(dir.join(name), "original")?;
        }
        replace(&dir.join("a"), |tmp| Ok(fs::write(tmp, "new")?))?;
        assert!(replace(&dir.join("b"), |tmp| {
            fs::write(tmp, "partial")?;
            anyhow::bail!("simulated failure")
        })
        .is_err());
        let backup = fs::read_dir(&dir)?
            .flatten()
            .find(|f| f.path().extension().is_some_and(|x| x == "bak"))
            .unwrap();
        assert_eq!(fs::read(dir.join("a"))?, b"new");
        fs::copy(backup.path(), dir.join("a"))?;
        for name in ["a", "b", "c"] {
            assert_eq!(fs::read(dir.join(name))?, b"original");
        }
        fs::remove_dir_all(dir)?;
        Ok(())
    }
}
