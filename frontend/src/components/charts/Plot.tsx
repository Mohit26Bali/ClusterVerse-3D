/** Custom partial Plotly bundle. Import this module only through React.lazy. */
import Plotly from "plotly.js/lib/core";
import bar from "plotly.js/lib/bar";
import heatmap from "plotly.js/lib/heatmap";
import histogram from "plotly.js/lib/histogram";
import scatter from "plotly.js/lib/scatter";
import scatter3d from "plotly.js/lib/scatter3d";
import scattergl from "plotly.js/lib/scattergl";
import createPlotlyComponent from "react-plotly.js/factory";

Plotly.register([bar, heatmap, histogram, scatter, scatter3d, scattergl]);

export default createPlotlyComponent(Plotly);
