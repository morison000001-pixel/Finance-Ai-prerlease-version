package ch.qos.logback.core.util;

import ch.qos.logback.core.Context;
import ch.qos.logback.core.CoreConstants;
import ch.qos.logback.core.status.Status;
import ch.qos.logback.core.status.StatusManager;
import ch.qos.logback.core.status.StatusUtil;
import java.io.PrintStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.util.Iterator;
import java.util.List;
import java.util.Objects;

/**
 * Minimal backport of Logback 1.5's {@code StatusPrinter2} for compatibility with Spring Boot 3.3.
 * Delegates to existing Logback 1.4 APIs while preserving the newer class signature.
 */
public class StatusPrinter2 {

    private static final CachingDateFormatter CACHING_DATE_FORMAT = new CachingDateFormatter("HH:mm:ss,SSS");

    private PrintStream printStream = System.out;

    public StatusPrinter2() {
    }

    public void setPrintStream(PrintStream printStream) {
        this.printStream = (printStream != null) ? printStream : System.out;
    }

    public void printInCaseOfErrorsOrWarnings(Context context) {
        printInCaseOfErrorsOrWarnings(context, 0L);
    }

    public void printInCaseOfErrorsOrWarnings(Context context, long threshold) {
        StatusManager statusManager = resolveStatusManager(context);
        if (statusManager == null) {
            return;
        }
        StatusUtil statusUtil = new StatusUtil(context);
        if (statusUtil.getHighestLevel(threshold) >= Status.WARN) {
            print(statusManager, threshold);
        }
    }

    public void printIfErrorsOccured(Context context) {
        StatusManager statusManager = resolveStatusManager(context);
        if (statusManager == null) {
            return;
        }
        StatusUtil statusUtil = new StatusUtil(context);
        if (statusUtil.getHighestLevel(0L) == Status.ERROR) {
            print(statusManager);
        }
    }

    public void print(Context context) {
        print(context, 0L);
    }

    public void print(Context context, long threshold) {
        StatusManager statusManager = resolveStatusManager(context);
        if (statusManager == null) {
            return;
        }
        print(statusManager, threshold);
    }

    public void print(StatusManager statusManager) {
        print(statusManager, 0L);
    }

    public void print(StatusManager statusManager, long threshold) {
        if (statusManager == null) {
            return;
        }
        List<Status> filtered = StatusUtil.filterStatusListByTimeThreshold(statusManager.getCopyOfStatusList(), threshold);
        print(filtered);
    }

    public void print(List<Status> statuses) {
        if (statuses == null || statuses.isEmpty()) {
            return;
        }
        StringBuilder builder = new StringBuilder();
        buildStrFromStatusList(builder, statuses);
        printStream.println(builder);
    }

    private StatusManager resolveStatusManager(Context context) {
        Objects.requireNonNull(context, "Context argument cannot be null");
        StatusManager statusManager = context.getStatusManager();
        if (statusManager == null) {
            printStream.println(context.getName() + " has no status manager");
        }
        return statusManager;
    }

    private void buildStrFromStatusList(StringBuilder builder, List<Status> statuses) {
        for (Status status : statuses) {
            buildStr(builder, "", status);
        }
    }

    private void appendThrowable(StringBuilder builder, Throwable throwable) {
        if (throwable == null) {
            return;
        }
        StringWriter stringWriter = new StringWriter();
        throwable.printStackTrace(new PrintWriter(stringWriter));
        builder.append(stringWriter);
    }

    public void buildStr(StringBuilder builder, String indent, Status status) {
        if (status == null) {
            return;
        }
        String prefix = indent;
        builder.append(prefix);
        if (CACHING_DATE_FORMAT != null) {
            builder.append(CACHING_DATE_FORMAT.format(status.getTimestamp()))
                    .append(' ');
        }
        builder.append(status).append(CoreConstants.LINE_SEPARATOR);
        appendThrowable(builder, status.getThrowable());
        if (status.hasChildren()) {
            Iterator<Status> iterator = status.iterator();
            while (iterator.hasNext()) {
                buildStr(builder, indent + "  ", iterator.next());
            }
        }
    }
}
