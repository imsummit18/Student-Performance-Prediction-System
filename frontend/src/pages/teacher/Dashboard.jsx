import React, { useState, useEffect } from 'react';
import { 
    Box, Typography, Grid, Card, CardContent, Divider, CircularProgress,
    Alert, useTheme, Avatar, Button, Chip, Paper, Stack, Table, TableBody,
    TableCell, TableContainer, TableHead, TableRow
} from '@mui/material';
import { 
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, LineChart, Line, Legend
} from 'recharts';
import {
  School as SchoolIcon,
  TrendingUp as TrendingUpIcon,
  Warning as WarningIcon,
  Groups as GroupsIcon,
  Class as ClassIcon,
  FactCheck as FactCheckIcon
} from '@mui/icons-material';

import { api, endpoints } from '../../services/api';
import PageTitle from '../../components/PageTitle';
import { StatCard, ChartCard, DashboardHeader, DashboardLoading } from '../../components/DashboardUI';

const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042'];

const TeacherDashboard = () => {
    const theme = useTheme();
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [stats, setStats] = useState(null);
    const [earlyWarning, setEarlyWarning] = useState(null);
    const [riskLoading, setRiskLoading] = useState(false);
    const [riskError, setRiskError] = useState(null);

    useEffect(() => {
        const fetchStats = async () => {
            setLoading(true);
            try {
                const response = await api.get(endpoints.dashboard.teacher);
                const data = await response.json();

                if (data.success) {
                    setStats(data);
                } else {
                    throw new Error(data.message || "Unable to load statistics.");
                }
            } catch (err) {
                console.error(err);
                setError(err.message);
            } finally {
                setLoading(false);
            }
        };

        fetchStats();
    }, []);

    const runEarlyWarningScan = async () => {
        setRiskLoading(true);
        setRiskError(null);
        try {
            const response = await api.post(endpoints.ml.teacherEarlyWarning, {});
            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.error || data.message || 'Unable to run the early-warning scan.');
            }
            setEarlyWarning(data);
        } catch (scanError) {
            setRiskError(scanError.message || 'Unable to run the early-warning scan.');
        } finally {
            setRiskLoading(false);
        }
    };

    if (loading) return <DashboardLoading />;
    if (error) return <Box p={3}><Alert severity="error">{error}</Alert></Box>;

    return (
        <Box>
            <PageTitle
                title="Student Performance Prediction System - Teacher Portal"
                description="Teacher dashboard: classes, students and performance."
            />
            <DashboardHeader
                eyebrow="Teacher workspace"
                title="Teacher Portal"
                description="Class, performance and engagement monitoring."
            />

            {/* --- 4 CARDS --- */}
            <Grid container spacing={3} mb={4}>
                <Grid item xs={12} sm={6} md={3}>
                    <StatCard 
                        title="My Classes"
                        value={stats?.cards?.total_classes || 0}
                        icon={<ClassIcon />}
                        color={theme.palette.primary.main}
                        subtitle="Active classes"
                    />
                </Grid>
                <Grid item xs={12} sm={6} md={3}>
                    <StatCard 
                        title="Total Students"
                        value={stats?.cards?.total_students || 0}
                        icon={<GroupsIcon />}
                        color={theme.palette.secondary.main}
                        subtitle="Under your responsibility"
                    />
                </Grid>
                <Grid item xs={12} sm={6} md={3}>
                    <StatCard 
                        title="General Average"
                        value={stats?.cards?.my_avg || "N/A"}
                        icon={<TrendingUpIcon />}
                        color={theme.palette.success.main}
                        subtitle="Average across your subjects"
                    />
                </Grid>
                <Grid item xs={12} sm={6} md={3}>
                    <StatCard 
                        title="At-Risk Students"
                        value={stats?.cards?.at_risk_count || 0}
                        icon={<WarningIcon />}
                        color={theme.palette.error.main}
                        subtitle="Need support"
                    />
                </Grid>
            </Grid>

            <Box component="section" aria-labelledby="early-warning-title" sx={{ mb: 4 }}>
                <Stack
                    direction={{ xs: 'column', sm: 'row' }}
                    alignItems={{ xs: 'stretch', sm: 'center' }}
                    justifyContent="space-between"
                    spacing={1.5}
                    sx={{ mb: 2 }}
                >
                    <Box>
                        <Typography id="early-warning-title" variant="h6" fontWeight={800}>
                            Early warning
                        </Typography>
                        <Typography variant="body2" color="text.secondary">
                            Risk is based on the existing model and recorded semester grades. Attendance is not used.
                        </Typography>
                    </Box>
                    <Button
                        variant="contained"
                        startIcon={riskLoading ? <CircularProgress size={18} color="inherit" /> : <FactCheckIcon />}
                        disabled={riskLoading}
                        onClick={runEarlyWarningScan}
                        sx={{ alignSelf: { xs: 'stretch', sm: 'auto' } }}
                    >
                        {riskLoading ? 'Scanning...' : 'Run risk scan'}
                    </Button>
                </Stack>

                {riskError && <Alert severity="error" sx={{ mb: 2 }}>{riskError}</Alert>}

                {earlyWarning && (
                    <>
                        <Grid container spacing={1.5} sx={{ mb: 2 }}>
                            {[
                                { key: 'high', label: 'High risk', color: 'error' },
                                { key: 'medium', label: 'Medium risk', color: 'warning' },
                                { key: 'low', label: 'Low risk', color: 'success' },
                                { key: 'not_analyzed', label: 'Not analyzed', color: 'default' },
                            ].map((item) => (
                                <Grid item xs={6} sm={3} key={item.key}>
                                    <Paper variant="outlined" sx={{ p: 1.5, height: '100%' }}>
                                        <Typography variant="caption" color="text.secondary">
                                            {item.label}
                                        </Typography>
                                        <Typography variant="h5" fontWeight={800}>
                                            {earlyWarning.summary?.[item.key] ?? 0}
                                        </Typography>
                                    </Paper>
                                </Grid>
                            ))}
                        </Grid>

                        {earlyWarning.students?.length ? (
                            <TableContainer component={Paper} variant="outlined">
                                <Table size="small" aria-label="Student early-warning risk results">
                                    <TableHead>
                                        <TableRow>
                                            <TableCell>Student</TableCell>
                                            <TableCell>Class</TableCell>
                                            <TableCell>Risk</TableCell>
                                            <TableCell align="right">Predicted average</TableCell>
                                            <TableCell>Grade factors</TableCell>
                                        </TableRow>
                                    </TableHead>
                                    <TableBody>
                                        {earlyWarning.students.map((student) => (
                                            <TableRow key={student.student_id} hover>
                                                <TableCell sx={{ fontWeight: 700 }}>{student.student_name}</TableCell>
                                                <TableCell>{student.class_name}</TableCell>
                                                <TableCell>
                                                    <Chip
                                                        size="small"
                                                        label={student.risk_level}
                                                        color={student.risk_level === 'High' ? 'error' : student.risk_level === 'Medium' ? 'warning' : 'success'}
                                                    />
                                                </TableCell>
                                                <TableCell align="right">
                                                    {Number.isFinite(Number(student.predicted_average))
                                                        ? Number(student.predicted_average).toFixed(2)
                                                        : 'N/A'}
                                                </TableCell>
                                                <TableCell>
                                                    <Stack spacing={0.25}>
                                                        {(student.factors || []).map((factor) => (
                                                            <Typography key={factor} variant="body2">{factor}</Typography>
                                                        ))}
                                                        <Typography variant="caption" color="text.secondary">
                                                            {student.explanation_note}
                                                        </Typography>
                                                        {student.alert_generated && (
                                                            <Typography variant="caption" color="error.main" fontWeight={700}>
                                                                High-risk alert generated
                                                            </Typography>
                                                        )}
                                                    </Stack>
                                                </TableCell>
                                            </TableRow>
                                        ))}
                                    </TableBody>
                                </Table>
                            </TableContainer>
                        ) : (
                            <Alert severity="info" variant="outlined">
                                No students have enough recorded semester grades for a risk prediction.
                            </Alert>
                        )}
                    </>
                )}
            </Box>

            {/* --- 4 CHARTS (GRID 2x2) --- */}
            <Grid container spacing={3}>
                
                {/* Chart 1: Class Comparison (Bar) */}
                <Grid item xs={12} md={6}>
                    <ChartCard 
                        title="Class Comparison (Average)"
                        subtitle="Average performance by class"
                        chartType="bar"
                        data={stats?.charts?.class_comparison}
                        dataKeys={['avg']}
                        colors={[theme.palette.primary.main]}
                        xAxisDataKey="name"
                        yAxisDomain={[0, 20]}
                        loading={loading}
                        error={error}
                    />
                </Grid>

                {/* Chart 2: Grade Distribution (Bar) */}
                <Grid item xs={12} md={6}>
                    <ChartCard 
                        title="Grade Distribution"
                        subtitle="How students are performing across grades"
                        chartType="bar"
                        data={stats?.charts?.grade_distribution}
                        dataKeys={['count']}
                        colors={[theme.palette.secondary.main]}
                        xAxisDataKey="range"
                        yAxisAllowDecimals={false}
                        loading={loading}
                        error={error}
                    />
                </Grid>

                {/* Chart 3: Pass/Fail Rate (Donut) */}
                <Grid item xs={12} md={6}>
                    <ChartCard 
                        title="Global Success Rate"
                        subtitle="Overall pass/fail rate"
                        chartType="pie"
                        data={stats?.charts?.pass_fail}
                        dataKeys={['value']}
                        colors={[theme.palette.success.main, theme.palette.error.main]}
                        innerRadius={60}
                        outerRadius={100}
                        label={({name, percent}) => `${(percent * 100).toFixed(0)}%`}
                        loading={loading}
                        error={error}
                    />
                </Grid>

                 {/* Chart 4: Activity Trend (Line) */}
                 <Grid item xs={12} md={6}>
                    <ChartCard 
                        title="Activity and Participation Trend"
                        subtitle="Engagement over time"
                        chartType="line"
                        data={stats?.charts?.activity_trend}
                        dataKeys={['msgs', 'files']}
                        colors={[theme.palette.primary.main, theme.palette.secondary.main]}
                        xAxisDataKey="month"
                        loading={loading}
                        error={error}
                    />
                </Grid>

            </Grid>
        </Box>
    );
};

export default TeacherDashboard;
