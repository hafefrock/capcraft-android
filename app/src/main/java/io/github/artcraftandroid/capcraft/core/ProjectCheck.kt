package io.github.artcraftandroid.capcraft.core

import java.io.File

/**
 * Asks the Rust engine to read the saved projects and report what it could not
 * take, before any export is written in Rust. Read only: nothing is changed.
 * The answers go to the debug log ("Copy debug log" in the app).
 */
internal object ProjectCheck {
    private const val TAG = "ProjectCheck"
    private const val MAX_PROJECTS = 5

    fun runInBackground(cacheDir: File) {
        Thread({ run(cacheDir) }, "capcraft-project-check").apply {
            isDaemon = true
            priority = Thread.MIN_PRIORITY
        }.start()
    }

    private fun run(cacheDir: File) {
        // A native crash cannot be caught. The marker stays behind if the last
        // check died, so it cannot take the app down on every start.
        val marker = File(cacheDir, "project-check-running")
        try {
            if (!NativeRustBridge.ensureLoaded()) return
            if (marker.exists()) {
                PerfLog.w(TAG, "skipped: the last check did not finish")
                marker.delete()
                return
            }
            marker.createNewFile()
            val projects = listProjects().take(MAX_PROJECTS)
            PerfLog.i(TAG, "checking ${projects.size} project(s)")
            for (project in projects) {
                val doc = ProjectLibrary.docFile(File(project.path)).readText()
                PerfLog.i(TAG, "'${project.name}': ${nativeCheckProject(doc)}")
            }
            marker.delete()
        } catch (t: Throwable) {
            marker.delete()
            PerfLog.w(TAG, "project check failed: ${t.message}")
        }
    }

    @JvmStatic
    private external fun nativeCheckProject(projectJson: String): String
}
