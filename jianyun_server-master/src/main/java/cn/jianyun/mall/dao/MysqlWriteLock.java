package cn.jianyun.mall.dao;

import com.zaxxer.hikari.HikariDataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.CannotAcquireLockException;
import org.springframework.jdbc.datasource.DataSourceUtils;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

@Component
final class MysqlWriteLock {
    private static final Logger LOGGER = LoggerFactory.getLogger(MysqlWriteLock.class);
    private static final String LOCK_NAME = "CONCAT('mall-java-write:', LEFT(SHA2(DATABASE(), 256), 40))";
    private final DataSource dataSource;

    MysqlWriteLock(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    void acquire() {
        Connection connection = DataSourceUtils.getConnection(dataSource);
        try {
            if (!query(connection, "SELECT GET_LOCK(" + LOCK_NAME + ", 10)")) {
                throw new CannotAcquireLockException("MySQL business write lock timed out");
            }
        } catch (SQLException error) {
            discard(connection);
            throw new CannotAcquireLockException("Could not acquire MySQL business write lock", error);
        } finally {
            DataSourceUtils.releaseConnection(connection, dataSource);
        }

        // MySQL named locks belong to the connection and must outlive the transaction.
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCompletion(int status) {
                try {
                    if (!query(connection, "SELECT RELEASE_LOCK(" + LOCK_NAME + ")")) discard(connection);
                } catch (SQLException error) {
                    LOGGER.warn("Could not release MySQL business write lock");
                    discard(connection);
                }
            }
        });
    }

    private static boolean query(Connection connection, String sql) throws SQLException {
        try (Statement statement = connection.createStatement(); ResultSet result = statement.executeQuery(sql)) {
            return result.next() && result.getInt(1) == 1;
        }
    }

    private void discard(Connection connection) {
        if (dataSource instanceof HikariDataSource pool) {
            pool.evictConnection(connection);
            return;
        }
        try {
            connection.abort(Runnable::run);
        } catch (SQLException error) {
            LOGGER.error("Could not discard MySQL connection after a write lock failure");
        }
    }
}
