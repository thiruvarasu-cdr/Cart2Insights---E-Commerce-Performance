
# ============================================================
# CART2INSIGHTS - E-COMMERCE PERFORMANCE DASHBOARD
# Streamlit + MySQL + SQL + Plotly
# ============================================================

import streamlit as st
import pandas as pd
import mysql.connector
import plotly.express as px


# ============================================================
# 1. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="Cart2Insights Dashboard",
    page_icon="🛒",
    layout="wide"
)

st.title("🛒 Cart2Insights")
st.subheader("Decoding E-Commerce Performance")
st.markdown("---")


# ============================================================
# 2. MYSQL DATABASE CONNECTION
# ============================================================

def get_connection():

    return mysql.connector.connect(
        host=st.secrets["mysql"]["host"],
        user=st.secrets["mysql"]["user"],
        password=st.secrets["mysql"]["password"],
        database=st.secrets["mysql"]["database"],
        port=st.secrets["mysql"]["port"]
    )


# ============================================================
# 3. SQL QUERY EXECUTION FUNCTION
# ============================================================

@st.cache_data(ttl=300)
def run_query(query, params=None):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(query, params or ())

        columns = [column[0] for column in cursor.description]

        data = cursor.fetchall()

        return pd.DataFrame(data, columns=columns)

    finally:
        cursor.close()
        connection.close()


# ============================================================
# 4. DATAFRAME DISPLAY AND DOWNLOAD FUNCTION
# ============================================================

def show_data(df, key):

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )

    csv = df.to_csv(index=False).encode("utf-8")

    st.download_button(
        label="Download CSV",
        data=csv,
        file_name=f"{key}.csv",
        mime="text/csv",
        key=f"download_{key}"
    )


# ============================================================
# 5. SIDEBAR - DATE FILTERS
# ============================================================

st.sidebar.title("Dashboard Filters")

date_query = """
SELECT
    MIN(DATE(order_purchase_timestamp)),
    MAX(DATE(order_purchase_timestamp))
FROM orders
WHERE order_purchase_timestamp IS NOT NULL
"""

date_limits = run_query(date_query)

min_date = pd.to_datetime(date_limits.iloc[0, 0]).date()
max_date = pd.to_datetime(date_limits.iloc[0, 1]).date()

start_date = st.sidebar.date_input(
    "Start Date",
    value=min_date,
    min_value=min_date,
    max_value=max_date
)

end_date = st.sidebar.date_input(
    "End Date",
    value=max_date,
    min_value=min_date,
    max_value=max_date
)

if start_date > end_date:
    st.error("Start date cannot be later than end date.")
    st.stop()

date_params = (str(start_date), str(end_date))

DATE_FILTER = """
o.order_purchase_timestamp >= %s
AND o.order_purchase_timestamp < DATE_ADD(%s, INTERVAL 1 DAY)
"""

if st.sidebar.button("Refresh Dashboard"):
    st.cache_data.clear()
    st.rerun()


# ============================================================
# 6. BUSINESS OVERVIEW
# ============================================================

st.header("1. Business Overview")

overview_query = f"""
WITH revenue AS (

    SELECT
        COALESCE(SUM(op.payment_value), 0) AS total_revenue

    FROM orders o

    JOIN order_payments op
        ON o.order_id = op.order_id

    WHERE {DATE_FILTER}
),

order_stats AS (

    SELECT
        COUNT(DISTINCT o.order_id) AS total_orders,

        COUNT(DISTINCT c.customer_unique_id)
            AS total_customers

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    WHERE {DATE_FILTER}
),

review_stats AS (

    SELECT
        AVG(r.review_score) AS avg_review_score

    FROM orders o

    JOIN order_reviews r
        ON o.order_id = r.order_id

    WHERE {DATE_FILTER}
)

SELECT

    revenue.total_revenue,

    order_stats.total_orders,

    order_stats.total_customers,

    (SELECT COUNT(DISTINCT seller_id)
     FROM sellers) AS total_sellers,

    revenue.total_revenue /
        NULLIF(order_stats.total_orders, 0) AS avg_order_value,

    review_stats.avg_review_score

FROM revenue

CROSS JOIN order_stats

CROSS JOIN review_stats
"""

overview_params = date_params * 3

overview = run_query(
    overview_query,
    overview_params
)

revenue = overview["total_revenue"].iloc[0] or 0
orders = overview["total_orders"].iloc[0] or 0
customers = overview["total_customers"].iloc[0] or 0
sellers = overview["total_sellers"].iloc[0] or 0
aov = overview["avg_order_value"].iloc[0] or 0
avg_review = overview["avg_review_score"].iloc[0] or 0

col1, col2, col3 = st.columns(3)

col1.metric("Total Revenue", f"R$ {revenue:,.2f}")
col2.metric("Total Orders", f"{orders:,}")
col3.metric("Total Customers", f"{customers:,}")

col4, col5, col6 = st.columns(3)

col4.metric("Total Sellers", f"{sellers:,}")
col5.metric("Average Order Value", f"R$ {aov:,.2f}")
col6.metric("Average Review Score", f"{avg_review:.2f} / 5")

st.markdown("---")


# ============================================================
# 7. SALES ANALYSIS
# ============================================================

st.header("2. Sales Analysis")

tab1, tab2, tab3, tab4 = st.tabs([
    "Monthly Revenue",
    "Category Revenue",
    "Top Products",
    "Sales by Location"
])


# ------------------------------------------------------------
# 7.1 MONTHLY REVENUE TREND
# ------------------------------------------------------------

with tab1:

    monthly_query = f"""
    SELECT

        DATE_FORMAT(
            o.order_purchase_timestamp,
            '%Y-%m'
        ) AS month,

        SUM(op.payment_value) AS revenue,

        COUNT(DISTINCT o.order_id) AS total_orders

    FROM orders o

    JOIN order_payments op
        ON o.order_id = op.order_id

    WHERE {DATE_FILTER}

    GROUP BY month

    ORDER BY month
    """

    monthly_data = run_query(
        monthly_query,
        date_params
    )

    fig = px.line(
        monthly_data,
        x="month",
        y="revenue",
        markers=True,
        title="Monthly Revenue Trend",
        labels={
            "month": "Month",
            "revenue": "Revenue (R$)"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 7.2 REVENUE BY CATEGORY
# ------------------------------------------------------------

with tab2:

    category_query = f"""
    SELECT

        COALESCE(
            pct.product_category_name_english,
            p.product_category_name,
            'Unknown'
        ) AS category,

        SUM(oi.price) AS revenue,

        COUNT(*) AS items_sold

    FROM orders o

    JOIN order_items oi
        ON o.order_id = oi.order_id

    JOIN products p
        ON oi.product_id = p.product_id

    LEFT JOIN product_category_translation pct
        ON p.product_category_name = pct.product_category_name

    WHERE {DATE_FILTER}

    GROUP BY category

    ORDER BY revenue DESC
    """

    category_data = run_query(
        category_query,
        date_params
    )

    fig = px.bar(
        category_data.head(15),
        x="category",
        y="revenue",
        title="Top 15 Categories by Revenue",
        labels={
            "category": "Product Category",
            "revenue": "Revenue (R$)"
        }
    )

    fig.update_layout(xaxis_tickangle=-45)

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 7.3 TOP-SELLING PRODUCTS
# ------------------------------------------------------------

with tab3:

    products_query = f"""
    SELECT

        p.product_id,

        COALESCE(
            pct.product_category_name_english,
            p.product_category_name,
            'Unknown'
        ) AS category,

        COUNT(*) AS units_sold,

        SUM(oi.price) AS revenue

    FROM orders o

    JOIN order_items oi
        ON o.order_id = oi.order_id

    JOIN products p
        ON oi.product_id = p.product_id

    LEFT JOIN product_category_translation pct
        ON p.product_category_name = pct.product_category_name

    WHERE {DATE_FILTER}

    GROUP BY
        p.product_id,
        category

    ORDER BY units_sold DESC

    LIMIT 15
    """

    products_data = run_query(
        products_query,
        date_params
    )

    show_data(
        products_data,
        "top_products"
    )


# ------------------------------------------------------------
# 7.4 SALES BY LOCATION
# ------------------------------------------------------------

with tab4:

    location_query = f"""
    SELECT

        c.customer_state AS state,

        COUNT(DISTINCT o.order_id) AS total_orders,

        SUM(op.payment_value) AS revenue

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    JOIN order_payments op
        ON o.order_id = op.order_id

    WHERE {DATE_FILTER}

    GROUP BY c.customer_state

    ORDER BY revenue DESC
    """

    location_data = run_query(
        location_query,
        date_params
    )

    fig = px.bar(
        location_data,
        x="state",
        y="revenue",
        title="Revenue by Customer State",
        labels={
            "state": "State",
            "revenue": "Revenue (R$)"
        }
    )

    st.plotly_chart(fig, use_container_width=True)

st.markdown("---")


# ============================================================
# 8. CUSTOMER ANALYSIS
# ============================================================

st.header("3. Customer Analysis")

tab1, tab2, tab3, tab4 = st.tabs([
    "Customer Distribution",
    "Customer Spending",
    "New vs Repeat",
    "Top Customers"
])


# ------------------------------------------------------------
# 8.1 CUSTOMER DISTRIBUTION
# ------------------------------------------------------------

with tab1:

    customer_distribution_query = f"""
    SELECT

        c.customer_state AS state,

        COUNT(DISTINCT c.customer_unique_id) AS customers

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    WHERE {DATE_FILTER}

    GROUP BY c.customer_state

    ORDER BY customers DESC
    """

    customer_distribution = run_query(
        customer_distribution_query,
        date_params
    )

    fig = px.pie(
        customer_distribution,
        names="state",
        values="customers",
        title="Customer Distribution by State"
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 8.2 CUSTOMER SPENDING
# ------------------------------------------------------------

with tab2:

    spending_query = f"""
    SELECT

        c.customer_unique_id,

        COUNT(DISTINCT o.order_id) AS total_orders,

        SUM(payment_data.order_payment) AS total_spending,

        AVG(payment_data.order_payment) AS average_order_value

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    JOIN (

        SELECT
            order_id,
            SUM(payment_value) AS order_payment

        FROM order_payments

        GROUP BY order_id

    ) payment_data

        ON o.order_id = payment_data.order_id

    WHERE {DATE_FILTER}

    GROUP BY c.customer_unique_id

    ORDER BY total_spending DESC
    """

    spending_data = run_query(
        spending_query,
        date_params
    )

    fig = px.histogram(
        spending_data,
        x="total_spending",
        nbins=30,
        title="Distribution of Customer Spending",
        labels={
            "total_spending": "Customer Spending (R$)"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 8.3 NEW VS REPEAT CUSTOMERS
# ------------------------------------------------------------

with tab3:

    repeat_query = f"""
    WITH customer_orders AS (

        SELECT

            c.customer_unique_id,

            COUNT(DISTINCT o.order_id) AS order_count

        FROM orders o

        JOIN customers c
            ON o.customer_id = c.customer_id

        WHERE {DATE_FILTER}

        GROUP BY c.customer_unique_id
    )

    SELECT

        CASE

            WHEN order_count = 1
            THEN 'Single-order Customer'

            ELSE 'Repeat Customer'

        END AS customer_type,

        COUNT(*) AS customer_count

    FROM customer_orders

    GROUP BY customer_type
    """

    repeat_data = run_query(
        repeat_query,
        date_params
    )

    fig = px.pie(
        repeat_data,
        names="customer_type",
        values="customer_count",
        title="Single-order vs Repeat Customers"
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 8.4 TOP CUSTOMERS
# ------------------------------------------------------------

with tab4:

    top_customers_query = f"""
    SELECT

        c.customer_unique_id,

        COUNT(DISTINCT o.order_id) AS total_orders,

        SUM(payment_data.order_payment) AS total_spending,

        RANK() OVER (
            ORDER BY SUM(payment_data.order_payment) DESC
        ) AS customer_rank

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    JOIN (

        SELECT
            order_id,
            SUM(payment_value) AS order_payment

        FROM order_payments

        GROUP BY order_id

    ) payment_data

        ON o.order_id = payment_data.order_id

    WHERE {DATE_FILTER}

    GROUP BY c.customer_unique_id

    ORDER BY customer_rank

    LIMIT 20
    """

    top_customers = run_query(
        top_customers_query,
        date_params
    )

    show_data(
        top_customers,
        "top_customers"
    )

st.markdown("---")


# ============================================================
# 9. SELLER & PRODUCT ANALYSIS
# ============================================================

st.header("4. Seller & Product Analysis")

tab1, tab2, tab3 = st.tabs([
    "Top Sellers",
    "Seller Revenue",
    "Seller Ratings"
])


# ------------------------------------------------------------
# 9.1 TOP SELLERS
# ------------------------------------------------------------

with tab1:

    seller_query = f"""
    SELECT

        s.seller_id,

        s.seller_state,

        COUNT(DISTINCT o.order_id) AS total_orders,

        SUM(oi.price) AS revenue,

        RANK() OVER (
            ORDER BY SUM(oi.price) DESC
        ) AS seller_rank

    FROM orders o

    JOIN order_items oi
        ON o.order_id = oi.order_id

    JOIN sellers s
        ON oi.seller_id = s.seller_id

    WHERE {DATE_FILTER}

    GROUP BY
        s.seller_id,
        s.seller_state

    ORDER BY seller_rank

    LIMIT 20
    """

    seller_data = run_query(
        seller_query,
        date_params
    )

    show_data(
        seller_data,
        "top_sellers"
    )


# ------------------------------------------------------------
# 9.2 SELLER REVENUE
# ------------------------------------------------------------

with tab2:

    seller_revenue_query = f"""
    SELECT

        s.seller_state,

        SUM(oi.price) AS revenue,

        COUNT(*) AS items_sold,

        COUNT(DISTINCT o.order_id) AS total_orders

    FROM orders o

    JOIN order_items oi
        ON o.order_id = oi.order_id

    JOIN sellers s
        ON oi.seller_id = s.seller_id

    WHERE {DATE_FILTER}

    GROUP BY s.seller_state

    ORDER BY revenue DESC
    """

    seller_revenue = run_query(
        seller_revenue_query,
        date_params
    )

    fig = px.bar(
        seller_revenue,
        x="seller_state",
        y="revenue",
        title="Seller Revenue by State",
        labels={
            "seller_state": "Seller State",
            "revenue": "Revenue (R$)"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 9.3 SELLER RATINGS
# ------------------------------------------------------------

with tab3:

    seller_rating_query = f"""
    WITH seller_orders AS (

        SELECT DISTINCT

            oi.seller_id,

            o.order_id

        FROM orders o

        JOIN order_items oi
            ON o.order_id = oi.order_id

        WHERE {DATE_FILTER}
    ),

    seller_reviews AS (

        SELECT

            so.seller_id,

            AVG(r.review_score) AS average_rating,

            COUNT(DISTINCT r.review_id) AS total_reviews

        FROM seller_orders so

        JOIN order_reviews r
            ON so.order_id = r.order_id

        GROUP BY so.seller_id
    )

    SELECT

        s.seller_id,

        s.seller_state,

        sr.average_rating,

        sr.total_reviews

    FROM seller_reviews sr

    JOIN sellers s
        ON sr.seller_id = s.seller_id

    ORDER BY average_rating DESC

    LIMIT 20
    """

    seller_ratings = run_query(
        seller_rating_query,
        date_params
    )

    show_data(
        seller_ratings,
        "seller_ratings"
    )

st.markdown("---")


# ============================================================
# 10. DELIVERY ANALYSIS
# ============================================================

st.header("5. Delivery Analysis")

tab1, tab2, tab3, tab4 = st.tabs([
    "Average Delivery Time",
    "On-time vs Delayed",
    "Delivery by Location",
    "Delivery vs Review Score"
])


# ------------------------------------------------------------
# 10.1 AVERAGE DELIVERY TIME
# ------------------------------------------------------------

with tab1:

    delivery_time_query = f"""
    SELECT

        AVG(
            DATEDIFF(
                o.order_delivered_customer_date,
                o.order_purchase_timestamp
            )
        ) AS avg_delivery_days

    FROM orders o

    WHERE {DATE_FILTER}

    AND o.order_status = 'delivered'

    AND o.order_delivered_customer_date IS NOT NULL
    """

    delivery_time = run_query(
        delivery_time_query,
        date_params
    )

    avg_delivery_days = delivery_time[
        "avg_delivery_days"
    ].iloc[0]

    st.metric(
        "Average Delivery Time",

        f"{avg_delivery_days:.2f} days"
        if pd.notna(avg_delivery_days)
        else "N/A"
    )


# ------------------------------------------------------------
# 10.2 ON-TIME VS DELAYED ORDERS
# ------------------------------------------------------------

with tab2:

    delivery_status_query = f"""
    SELECT

        CASE

            WHEN order_delivered_customer_date
                 <= order_estimated_delivery_date

            THEN 'On Time'

            ELSE 'Delayed'

        END AS delivery_status,

        COUNT(*) AS total_orders

    FROM orders o

    WHERE {DATE_FILTER}

    AND o.order_status = 'delivered'

    AND o.order_delivered_customer_date IS NOT NULL

    AND o.order_estimated_delivery_date IS NOT NULL

    GROUP BY delivery_status
    """

    delivery_status = run_query(
        delivery_status_query,
        date_params
    )

    fig = px.pie(
        delivery_status,
        names="delivery_status",
        values="total_orders",
        title="On-time vs Delayed Deliveries"
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 10.3 DELIVERY PERFORMANCE BY LOCATION
# ------------------------------------------------------------

with tab3:

    delivery_location_query = f"""
    SELECT

        c.customer_state AS state,

        AVG(
            DATEDIFF(
                o.order_delivered_customer_date,
                o.order_purchase_timestamp
            )
        ) AS avg_delivery_days,

        COUNT(*) AS delivered_orders

    FROM orders o

    JOIN customers c
        ON o.customer_id = c.customer_id

    WHERE {DATE_FILTER}

    AND o.order_status = 'delivered'

    AND o.order_delivered_customer_date IS NOT NULL

    GROUP BY c.customer_state

    ORDER BY avg_delivery_days
    """

    delivery_location = run_query(
        delivery_location_query,
        date_params
    )

    fig = px.bar(
        delivery_location,
        x="state",
        y="avg_delivery_days",
        title="Average Delivery Time by State",
        labels={
            "state": "Customer State",
            "avg_delivery_days": "Average Delivery Days"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 10.4 DELIVERY DELAY VS REVIEW SCORE
# ------------------------------------------------------------

with tab4:

    delivery_review_query = f"""
    WITH delivery_data AS (

        SELECT

            o.order_id,

            CASE

                WHEN o.order_delivered_customer_date
                     > o.order_estimated_delivery_date

                THEN 'Delayed'

                ELSE 'On Time'

            END AS delivery_status

        FROM orders o

        WHERE {DATE_FILTER}

        AND o.order_status = 'delivered'

        AND o.order_delivered_customer_date IS NOT NULL

        AND o.order_estimated_delivery_date IS NOT NULL
    )

    SELECT

        dd.delivery_status,

        AVG(r.review_score) AS average_review_score,

        COUNT(DISTINCT r.review_id) AS total_reviews

    FROM delivery_data dd

    JOIN order_reviews r
        ON dd.order_id = r.order_id

    GROUP BY dd.delivery_status
    """

    delivery_review = run_query(
        delivery_review_query,
        date_params
    )

    fig = px.bar(
        delivery_review,
        x="delivery_status",
        y="average_review_score",
        title="Delivery Status vs Average Review Score",
        labels={
            "delivery_status": "Delivery Status",
            "average_review_score": "Average Review Score"
        }
    )

    st.plotly_chart(fig, use_container_width=True)

st.markdown("---")


# ============================================================
# 11. CUSTOMER EXPERIENCE
# ============================================================

st.header("6. Customer Experience")

tab1, tab2, tab3 = st.tabs([
    "Review Distribution",
    "Reviews by Category",
    "Rating vs Delivery"
])


# ------------------------------------------------------------
# 11.1 REVIEW SCORE DISTRIBUTION
# ------------------------------------------------------------

with tab1:

    review_distribution_query = f"""
    SELECT

        r.review_score,

        COUNT(DISTINCT r.review_id) AS total_reviews

    FROM orders o

    JOIN order_reviews r
        ON o.order_id = r.order_id

    WHERE {DATE_FILTER}

    GROUP BY r.review_score

    ORDER BY r.review_score
    """

    review_distribution = run_query(
        review_distribution_query,
        date_params
    )

    fig = px.bar(
        review_distribution,
        x="review_score",
        y="total_reviews",
        title="Review Score Distribution",
        labels={
            "review_score": "Review Score",
            "total_reviews": "Number of Reviews"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 11.2 REVIEWS BY CATEGORY
# ------------------------------------------------------------

with tab2:

    category_review_query = f"""
    SELECT

        COALESCE(
            pct.product_category_name_english,
            p.product_category_name,
            'Unknown'
        ) AS category,

        AVG(r.review_score) AS average_review_score,

        COUNT(DISTINCT r.review_id) AS total_reviews

    FROM orders o

    JOIN order_reviews r
        ON o.order_id = r.order_id

    JOIN order_items oi
        ON o.order_id = oi.order_id

    JOIN products p
        ON oi.product_id = p.product_id

    LEFT JOIN product_category_translation pct
        ON p.product_category_name = pct.product_category_name

    WHERE {DATE_FILTER}

    GROUP BY category

    ORDER BY average_review_score DESC
    """

    category_reviews = run_query(
        category_review_query,
        date_params
    )

    fig = px.bar(
        category_reviews.head(15),
        x="category",
        y="average_review_score",
        title="Average Review Score by Category",
        labels={
            "category": "Category",
            "average_review_score": "Average Review Score"
        }
    )

    fig.update_layout(xaxis_tickangle=-45)

    st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------
# 11.3 RATING VS DELIVERY PERFORMANCE
# ------------------------------------------------------------

with tab3:

    rating_delivery_query = f"""
    SELECT

        CASE

            WHEN o.order_delivered_customer_date
                 <= o.order_estimated_delivery_date

            THEN 'On Time'

            ELSE 'Delayed'

        END AS delivery_status,

        r.review_score,

        COUNT(DISTINCT r.review_id) AS total_reviews

    FROM orders o

    JOIN order_reviews r
        ON o.order_id = r.order_id

    WHERE {DATE_FILTER}

    AND o.order_status = 'delivered'

    AND o.order_delivered_customer_date IS NOT NULL

    AND o.order_estimated_delivery_date IS NOT NULL

    GROUP BY
        delivery_status,
        r.review_score

    ORDER BY
        delivery_status,
        r.review_score
    """

    rating_delivery = run_query(
        rating_delivery_query,
        date_params
    )

    fig = px.bar(
        rating_delivery,
        x="review_score",
        y="total_reviews",
        color="delivery_status",
        barmode="group",
        title="Review Scores by Delivery Performance",
        labels={
            "review_score": "Review Score",
            "total_reviews": "Number of Reviews",
            "delivery_status": "Delivery Status"
        }
    )

    st.plotly_chart(fig, use_container_width=True)


# ============================================================
# 12. FOOTER
# ============================================================

st.markdown("---")

st.caption(
    "Cart2Insights | E-Commerce & Retail Analytics "
    "| Powered by Python, MySQL, SQL and Streamlit"
)
