package app.docedit.document;

import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.Map;

import app.docedit.common.Api;
import app.docedit.common.ApiError;
import app.docedit.common.Json;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class DocumentController {

    private final DocumentService documents;
    private final NumberingService numbering;

    public DocumentController(DocumentService documents, NumberingService numbering) {
        this.documents = documents;
        this.numbering = numbering;
    }

    @GetMapping("/documents")
    public Map<String, Object> list(@RequestParam Map<String, String> params) {
        return documents.list(params);
    }

    @GetMapping("/documents/default")
    public Map<String, Object> defaults(@RequestParam(defaultValue = "invoice") String type) {
        return documents.defaults(type);
    }

    @GetMapping("/documents/{id}")
    public Map<String, Object> get(@PathVariable long id) {
        return documents.get(id);
    }

    @PostMapping("/documents")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> create(@RequestBody JsonNode body) {
        return documents.create(body);
    }

    @PutMapping("/documents/{id}")
    public Map<String, Object> update(@PathVariable long id, @RequestBody JsonNode body) {
        return documents.update(id, body);
    }

    @DeleteMapping("/documents/{id}")
    public Map<String, Object> delete(@PathVariable long id) {
        documents.delete(id);
        return Api.ok();
    }

    @PostMapping("/documents/{id}/duplicate")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> duplicate(@PathVariable long id) {
        return documents.duplicate(id);
    }

    @PostMapping("/documents/{id}/convert")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, Object> convert(@PathVariable long id, @RequestParam(defaultValue = "false") boolean force,
                                       @RequestBody(required = false) JsonNode body) {
        return documents.convert(id, force || Json.bool(body, "force"));
    }

    // ---- numbering

    @PostMapping("/numbers/next")
    public Map<String, Object> next(@RequestBody(required = false) JsonNode body) {
        LocalDate day = day(Json.text(body, "date"));
        String type = Json.text(body, "type");
        return Api.ok("number", numbering.next(type, day));
    }

    @GetMapping("/numbers/peek")
    public Map<String, Object> peek(@RequestParam(defaultValue = "invoice") String type,
                                    @RequestParam(required = false) String date) {
        return Api.ok("number", numbering.peek(type, day(date == null ? "" : date)));
    }

    private LocalDate day(String s) {
        if (s == null || s.isBlank()) return numbering.today();
        try {
            return LocalDate.parse(s);
        } catch (DateTimeParseException e) {
            throw ApiError.unprocessable("invalid_date", "date must be an ISO date (YYYY-MM-DD).");
        }
    }
}
