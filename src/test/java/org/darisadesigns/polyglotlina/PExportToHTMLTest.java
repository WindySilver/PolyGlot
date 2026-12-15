 /*
 * Copyright (c) 2016-2026, WindySilver, 59417082+WindySilver@users.noreply.github.com
 * Licensed under: MIT Licence
 * See LICENSE.TXT included with this code to read the full license agreement.

 * THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
 * AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
 * IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
 * ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
 * LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
 * CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
 * SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
 * INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
 * CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 * ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
 * POSSIBILITY OF SUCH DAMAGE.
 */

package org.darisadesigns.polyglotlina;

import org.darisadesigns.polyglotlina.PExportToHTML;
import TestResources.DummyCore;

import java.io.File;
import java.io.IOException;
import java.nio.file.InvalidPathException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.UUID;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.TreeSet;

import static org.junit.jupiter.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

public class PExportToHTMLTest{

    // ---------- Shared helpers ----------

    private DictCore loadExportCore() throws Exception {
        DictCore core = DummyCore.newCore();
        core.readFile(PGTUtil.TESTRESOURCES + "Lodenkur_TEST_Export.pgd");
        return core;
    }

    private void runExport(String savePath, DictCore core) throws Exception {
        PExportToHTML.exportHTML(savePath, PGTUtil.TESTRESOURCES + "EmptyImage.png", "Foreword",
                true, true, true, "subtitle", "title", true, true, true, true, true, true, true,
                "0,1,2,3,4,5", core);
    }

    private static void assertCompleteHtml(Path file) throws IOException {
        String html = Files.readString(file, StandardCharsets.UTF_8);
        assertTrue(html.startsWith("<!DOCTYPE html>"), "File should start with the doctype: " + file);
        assertTrue(html.stripTrailing().endsWith("</html>"), "File should end with the closing html tag: " + file);
    }

    /** Exports into dir/fileName and asserts the file is complete and nothing else (no temp file) remains in dir. */
    private void assertExportsCleanly(Path dir, String fileName, DictCore core) throws Exception {
        Path target = dir.resolve(fileName);
        runExport(target.toString(), core);

        assertTrue(Files.exists(target), "Export file missing: " + target);
        assertCompleteHtml(target);

        try (Stream<Path> files = Files.list(dir)) {
            List<Path> remaining = files.collect(Collectors.toList());
            assertEquals(1, remaining.size(), "Only the final file should remain in " + dir + ", found: " + remaining);
        }
    }
    
    private static int countOccurrences(String text, String needle) {
        int count = 0;
        for (int i = text.indexOf(needle); i != -1; i = text.indexOf(needle, i + needle.length())) count++;
        return count;
    }
    
    private static List<String> findAll(String text, String regex) {
        Matcher m = Pattern.compile(regex).matcher(text);
        List<String> results = new java.util.ArrayList<>();
        while (m.find()) results.add(m.group(1));
        return results;
    }

    // ---------- Tests ----------

    @Test
    public void testHTMLExportSuccess(@TempDir Path tempDir){
        System.out.println("PExportToHTMLTest.testHTMLExportSuccess");

        try {
            // Get the dictionary file that'll be used to call the export system
            DictCore dictCore = loadExportCore();
            Path output = tempDir.resolve("Lodenkur_TEST_Export.html");
            runExport(output.toString(), dictCore);

            // The file is complete, which also shows the writer was flushed and closed before the move
            String html = Files.readString(output, StandardCharsets.UTF_8);
            assertTrue(html.startsWith("<!DOCTYPE html>"), "File should start with the doctype");
            assertTrue(html.stripTrailing().endsWith("</html>"), "File should end with the closing html tag");

            // Front page; also tests that given title and subtitle were set correctly
            assertTrue(html.contains("<title>title</title>"));
            assertTrue(html.contains("<h1>title</h1>"));
            assertTrue(html.contains("<h2>subtitle</h2>"));

            // Cover image
            assertTrue(html.contains("data:image/png;base64,"), "Cover image should be embedded");

            // Every enabled section is present
            for (String sectionId : List.of("foreword", "orthography", "gloss", "conLocal", "localCon", "phrasebook", "grammar")) {
                assertTrue(html.contains("<div id=\"" + sectionId + "\""), "Missing section: " + sectionId);
            }

            // Tags are balanced
            for (String tag : List.of("div", "table", "details", "ul")) {
                assertEquals(countOccurrences(html, "<" + tag + ">") + countOccurrences(html, "<" + tag + " "),
                        countOccurrences(html, "</" + tag + ">"), "Unbalanced <" + tag + "> tags");
            }

            // No duplicate ids, and every internal link resolves to an id
            List<String> ids = findAll(html, "\\sid=\"([^\"]+)\"");
            Set<String> uniqueIds = new HashSet<>(ids);

            Set<String> seen = new HashSet<>();
            Set<String> duplicateIds = ids.stream()
                    .filter(id -> !seen.add(id))   // add() returns false when the id was already seen
                    .collect(Collectors.toCollection(TreeSet::new));
            assertTrue(duplicateIds.isEmpty(), "Duplicate ids found: " + duplicateIds);
            for (String target : findAll(html, "href=\"#([^\"]+)\"")) {
                assertTrue(uniqueIds.contains(target), "Dangling link: #" + target);
            }

            // The finished file can be removed (only a meaningful check on Windows; on Linux deleting an open file works)
            assertDoesNotThrow(() -> Files.delete(output));

        } catch (Exception e) {
            fail(e);
        }
    }

    @Test
    public void testHTMLExportOverwritesLongerFile(@TempDir Path tempDir) throws Exception {
        System.out.println("PExportToHTMLTest.testHTMLExportOverwritesLongerFile");
    
        DictCore dictCore = loadExportCore();
        Path target = tempDir.resolve("Lodenkur_TEST_Export.html");
        String marker = "OLD-CONTENT-MARKER\n";
    
        // Reference export to learn how long a real export is, then remove it
        Path reference = tempDir.resolve("reference.html");
        runExport(reference.toString(), dictCore);
        long exportSize = Files.size(reference);
        Files.delete(reference);
    
        // Pre-existing file that is clearly longer than a real export
        int repeats = (int) (exportSize * 2 / marker.length()) + 1;
        Files.writeString(target, marker.repeat(repeats), StandardCharsets.UTF_8);
        assertTrue(Files.size(target) > exportSize, "Precondition: old file must be longer than a real export");
    
        runExport(target.toString(), dictCore);
    
        String html = Files.readString(target, StandardCharsets.UTF_8);
        assertFalse(html.contains("OLD-CONTENT-MARKER"), "Old content should be completely replaced");
        assertCompleteHtml(target); // leftovers from the longer old file would show up after </html>
    
        try (Stream<Path> files = Files.list(tempDir)) {
            List<Path> remaining = files.collect(Collectors.toList());
            assertEquals(1, remaining.size(), "Only the final file should remain, found: " + remaining);
        }
    }
    
    
    @Test
    public void testHTMLExportRelativePathNoDirectory() throws Exception {
        System.out.println("PExportToHTMLTest.testHTMLExportRelativePathNoDirectory");
    
        DictCore dictCore = loadExportCore();
        String fileName = "PExportToHTMLTest_relative_" + UUID.randomUUID() + ".html";
        assertNull(Paths.get(fileName).getParent(), "Precondition: the path must have no directory part");
    
        Path workingDir = Paths.get("").toAbsolutePath();
        try {
            runExport(fileName, dictCore);
        
            Path result = workingDir.resolve(fileName);
            assertTrue(Files.exists(result), "Export should be created in the working directory");
            assertCompleteHtml(result);
        
            try (Stream<Path> files = Files.list(workingDir)) {
                List<String> tempLeftovers = files.map(p -> p.getFileName().toString())
                        .filter(n -> n.startsWith(fileName + ".") && n.endsWith(".tmp"))
                        .collect(Collectors.toList());
                assertTrue(tempLeftovers.isEmpty(), "Temp files left behind: " + tempLeftovers);
            }
        } finally {
            // Clean up the final file and any temp file left by a failure
            try (Stream<Path> files = Files.list(workingDir)) {
                for (Path p : files.filter(p -> p.getFileName().toString().startsWith(fileName)).collect(Collectors.toList())) {
                    Files.deleteIfExists(p);
                }
            }
        }
    }
    
    
    @Test
    public void testHTMLExportPathWithSpaces(@TempDir Path tempDir) throws Exception {
        System.out.println("PExportToHTMLTest.testHTMLExportPathWithSpaces");
    
        DictCore dictCore = loadExportCore();
        Path dir = Files.createDirectories(tempDir.resolve("folder with spaces"));
    
        assertExportsCleanly(dir, "Lodenkur export with spaces.html", dictCore);
    }
    
    
    @Test
    public void testHTMLExportPathWithNonAscii(@TempDir Path tempDir) throws Exception {
        System.out.println("PExportToHTMLTest.testHTMLExportPathWithNonAscii");
    
        String fileName = "Lodenkur ünïcödé ñ 日本語.html";
        Path dir = null;
        try {
            dir = Files.createDirectories(tempDir.resolve("ünïcödé ñ 日本語"));
            dir.resolve(fileName); // throws if the file name can't be represented either
        } catch (InvalidPathException | IOException e) {
            dir = null;
        }
        assumeTrue(dir != null, "The filesystem or locale can't represent non-ASCII paths; skipping");
    
        assertExportsCleanly(dir, fileName, loadExportCore());
    }
}