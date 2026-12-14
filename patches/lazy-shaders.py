#!/usr/bin/env python3
"""Built-in effect shaders compile on first use instead of when the catalogue is built.

Building the catalogue took 4.5 s on a Redmi A3 (armeabi-v7a), about 95% of it compiling
the 201 built-in shaders. This makes the build lazy (measured on a desktop: 282 ms down to
5.6 ms; the shaders cost the same when they are used). Run from the repository root."""
import re,sys
p='src/crates/concat-effects/src/catalogue.rs'
s=open(p,encoding='utf-8').read()
def sub(old,new,count=1):
    global s
    assert s.count(old)==count,(s.count(old),old[:80])
    s=s.replace(old,new)

# 1. the slot type, before Package
sub('''/// One effect, ready to use.
#[derive(Clone, Debug)]
pub struct Package {''','''/// A compiled shader, or the means to compile it on first use.
///
/// Building the catalogue used to compile every built-in shader (stitching,
/// parsing and checking each module): 4.5 s on a slow phone, on every start,
/// for effects a project may never draw. A built-in's shader is now compiled
/// when something first asks for it. A package loaded from a folder is still
/// compiled as it loads, so a bad one is refused at install, and the tests
/// compile every built-in, so a broken one cannot ship.
#[derive(Clone, Debug)]
enum Slot<T> {
    Absent,
    Ready(T),
    Deferred(Box<str>, OnceLock<T>),
}

impl<T> Slot<T> {
    fn is_present(&self) -> bool {
        !matches!(self, Slot::Absent)
    }

    fn get(&self, compile: impl FnOnce(&str) -> T) -> Option<&T> {
        match self {
            Slot::Absent => None,
            Slot::Ready(value) => Some(value),
            Slot::Deferred(body, cell) => Some(cell.get_or_init(|| compile(body))),
        }
    }
}

/// One effect, ready to use.
#[derive(Clone, Debug)]
pub struct Package {''')

# 2. field types
sub('''    shader: Option<Shader>,
    /// The two-input shader, when the package is a transition: the GPU
    /// combines the outgoing and incoming pictures with it.
    transition: Option<TransitionShader>,''','''    shader: Slot<Shader>,
    /// The two-input shader, when the package is a transition: the GPU
    /// combines the outgoing and incoming pictures with it.
    transition: Slot<TransitionShader>,''')

# 3. constructors
sub('''        Package::from_manifest(Manifest::parse(manifest)?, fixtures, shader, None)
    }
''','''        Package::from_manifest(Manifest::parse(manifest)?, fixtures, shader, None, false)
    }

    /// `from_sources` for a built-in: its shader is compiled when first
    /// asked for, not now (see `Slot`).
    fn from_builtin_sources(
        manifest: &str,
        fixtures: Option<&str>,
        shader: Option<&str>,
    ) -> Result<Package, Error> {
        Package::from_manifest(Manifest::parse(manifest)?, fixtures, shader, None, true)
    }
''')
sub('''        shader: Option<&str>,
        table: Option<(std::path::PathBuf, Arc<Lut>)>,
    ) -> Result<Package, Error> {''','''        shader: Option<&str>,
        table: Option<(std::path::PathBuf, Arc<Lut>)>,
        defer: bool,
    ) -> Result<Package, Error> {''')

# 4. shader match
sub('''        let shader = match (&manifest.wgsl, body) {
            (Some(_), Some(body)) => Some(
                Shader::compile(&manifest, body)
                    .map_err(|message| invalid(format!("shader: {message}")))?,
            ),''','''        let shader = match (&manifest.wgsl, body) {
            (Some(_), Some(body)) if defer => Slot::Deferred(body.into(), OnceLock::new()),
            (Some(_), Some(body)) => Slot::Ready(
                Shader::compile(&manifest, body)
                    .map_err(|message| invalid(format!("shader: {message}")))?,
            ),''')
sub('''            (None, Some(_)) if manifest.transition.is_some() => None,''','''            (None, Some(_)) if manifest.transition.is_some() => Slot::Absent,''')
sub('''            (None, None) => None,
        };
        let transition = match (&manifest.transition, body) {
            (Some(_), Some(body)) => Some(
                TransitionShader::compile(&manifest, body)
                    .map_err(|message| invalid(format!("transition shader: {message}")))?,
            ),''','''            (None, None) => Slot::Absent,
        };
        let transition = match (&manifest.transition, body) {
            (Some(_), Some(body)) if defer => Slot::Deferred(body.into(), OnceLock::new()),
            (Some(_), Some(body)) => Slot::Ready(
                TransitionShader::compile(&manifest, body)
                    .map_err(|message| invalid(format!("transition shader: {message}")))?,
            ),''')
sub('''            (None, _) => None,
        };
        if shader.is_none()
            && transition.is_none()''','''            (None, _) => Slot::Absent,
        };
        if !shader.is_present()
            && !transition.is_present()''')
sub('''        if !probes.is_empty() && shader.is_none() && transition.is_none() {''','''        if !probes.is_empty() && !shader.is_present() && !transition.is_present() {''')
sub('''            if transition.is_some() && (probe.to.is_none() || probe.progress.is_none()) {''','''            if transition.is_present() && (probe.to.is_none() || probe.progress.is_none()) {''')
sub('''            if transition.is_none() && cut {''','''            if !transition.is_present() && cut {''')

# 5. accessors
sub('''        let shader = self.shader.as_ref()?;
        let intensity''','''        let shader = self.shader()?;
        let intensity''')
sub('''        let shader = self.transition.as_ref()?;
        let values''','''        let shader = self.transition()?;
        let values''')
sub('''    pub fn shader(&self) -> Option<&Shader> {
        self.shader.as_ref()
    }''','''    pub fn shader(&self) -> Option<&Shader> {
        self.shader.get(|body| {
            Shader::compile(&self.manifest, body)
                .unwrap_or_else(|message| panic!("built-in package {}: shader: {message}", self.id()))
        })
    }''')
sub('''    pub fn transition(&self) -> Option<&TransitionShader> {
        self.transition.as_ref()
    }''','''    pub fn transition(&self) -> Option<&TransitionShader> {
        self.transition.get(|body| {
            TransitionShader::compile(&self.manifest, body).unwrap_or_else(|message| {
                panic!("built-in package {}: transition shader: {message}", self.id())
            })
        })
    }''')

# 6. compiled_in uses the deferred constructor
sub('''            let package = Package::from_sources(manifest, *fixtures, *shader)
                .unwrap_or_else(|error| panic!("built-in package {folder}: {error}"));''','''            let package = Package::from_builtin_sources(manifest, *fixtures, *shader)
                .unwrap_or_else(|error| panic!("built-in package {folder}: {error}"));''')
open(p,'w',encoding='utf-8').write(s)
print("patched catalogue.rs")

# 7. the folder loader compiles eagerly, and the module imports OnceLock
s=open(p,encoding='utf-8').read()
a="""            table.map(|lut| (folder.to_path_buf(), lut)),
        )?;"""
assert s.count(a)==1
s=s.replace(a,"""            table.map(|lut| (folder.to_path_buf(), lut)),
            false,
        )?;""")
b='use std::sync::{Arc, RwLock};'
assert s.count(b)==1
s=s.replace(b,'use std::sync::{Arc, OnceLock, RwLock};')
open(p,'w',encoding='utf-8').write(s)

# 8. a test that compiles every built-in shader, since none compiles at load now
q='src/crates/concat-effects/src/lib.rs'
t=open(q,encoding='utf-8').read()
a="""    #[test]
    fn every_ffmpeg_package_pins_its_default_and_every_slider_bound() {"""
assert t.count(a)==1
t=t.replace(a,"""    #[test]
    fn every_built_in_shader_compiles() {
        // Built-in shaders compile on first use, not when the catalogue is
        // built, so this is the one place a broken one is caught before it ships.
        let mut compiled = 0;
        for package in Catalogue::builtin().packages() {
            compiled += usize::from(package.shader().is_some());
            compiled += usize::from(package.transition().is_some());
        }
        assert!(compiled >= 28, "only {compiled} built-in shaders compiled");
    }

"""+a)
open(q,'w',encoding='utf-8').write(t)
print("patched lib.rs")
