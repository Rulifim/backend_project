CREATE TABLE favorites (
    user_id INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    movie_id INTEGER NOT NULL REFERENCES movies (id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, movie_id)
);
